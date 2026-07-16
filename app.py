import os
import random
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.utils import secure_filename

from models import db, User, Categorie, Produit, Commande, NumeroMarchand, CodeVerification, DEFAULT_COMMISSION_RATE
from sms_provider import envoyer_sms

CODE_VALIDITE_MINUTES = 10
CODE_RENVOI_COOLDOWN_SECONDES = 60
CODE_MAX_TENTATIVES = 5

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXT = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-moi-en-production")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE_DIR, "marketplace.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 Mo max par image

db.init_app(app)
with app.app_context():
    db.create_all()
    categories_par_defaut = [
        ("Électronique", "📱"),
        ("Batteries & Énergie", "🔋"),
        ("Mode & Vêtements", "👕"),
        ("Maison & Cuisine", "🏠"),
        ("Véhicules", "🚗"),
        ("Autres", "📦"),
    ]
    for nom, icone in categories_par_defaut:
        if not Categorie.query.filter_by(nom=nom).first():
            db.session.add(Categorie(nom=nom, icone=icone))
    db.session.commit()


# ---------- Utilitaires ----------

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Connecte-toi d'abord.", "warning")
            return redirect(url_for("connexion", next=request.path))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user or not user.est_admin:
            flash("Accès réservé aux administrateurs.", "danger")
            return redirect(url_for("accueil"))
        return f(*args, **kwargs)
    return wrapper


def current_user():
    if "user_id" in session:
        return User.query.get(session["user_id"])
    return None


def generer_et_envoyer_code(telephone):
    """Crée un nouveau code OTP à 6 chiffres et l'envoie par SMS. Retourne (ok, message_erreur)."""
    # Anti-spam : refuser si un code a été envoyé il y a moins de 60 secondes
    dernier = (CodeVerification.query.filter_by(telephone=telephone)
               .order_by(CodeVerification.date_creation.desc()).first())
    if dernier and (datetime.utcnow() - dernier.date_creation).total_seconds() < CODE_RENVOI_COOLDOWN_SECONDES:
        attente = CODE_RENVOI_COOLDOWN_SECONDES - int((datetime.utcnow() - dernier.date_creation).total_seconds())
        return False, f"Attends {attente} secondes avant de redemander un code."

    code = f"{random.randint(0, 999999):06d}"
    entree = CodeVerification(
        telephone=telephone,
        code=code,
        date_expiration=datetime.utcnow() + timedelta(minutes=CODE_VALIDITE_MINUTES),
    )
    db.session.add(entree)
    db.session.commit()

    message = f"Bazary : ton code de vérification est {code}. Valable {CODE_VALIDITE_MINUTES} minutes."
    envoye = envoyer_sms(telephone, message)

    if not envoye:
        return False, "Impossible d'envoyer le SMS pour le moment. Réessaie."
    return True, None


def verifier_code(telephone, code_saisi):
    """Vérifie un code OTP saisi par l'utilisateur. Retourne (succes, message_erreur)."""
    entree = (CodeVerification.query.filter_by(telephone=telephone, utilise=False)
              .order_by(CodeVerification.date_creation.desc()).first())

    if not entree:
        return False, "Aucun code en attente. Demande un nouveau code."

    if datetime.utcnow() > entree.date_expiration:
        return False, "Ce code a expiré. Demande un nouveau code."

    if entree.tentatives >= CODE_MAX_TENTATIVES:
        return False, "Trop de tentatives. Demande un nouveau code."

    if entree.code != code_saisi.strip():
        entree.tentatives += 1
        db.session.commit()
        return False, "Code incorrect."

    entree.utilise = True
    db.session.commit()
    return True, None


@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "annee": datetime.utcnow().year}


# ---------- Pages publiques ----------

@app.route("/")
def accueil():
    q = request.args.get("q", "").strip()
    categorie_id = request.args.get("categorie", type=int)
    ville = request.args.get("ville", "").strip()

    query = Produit.query.filter_by(est_valide=True, est_actif=True)

    if q:
        query = query.filter(Produit.titre.ilike(f"%{q}%"))
    if categorie_id:
        query = query.filter_by(categorie_id=categorie_id)
    if ville:
        query = query.filter(Produit.ville.ilike(f"%{ville}%"))

    produits = query.order_by(Produit.date_creation.desc()).all()
    categories = Categorie.query.all()

    return render_template("accueil.html", produits=produits, categories=categories,
                            q=q, categorie_id=categorie_id, ville=ville)


@app.route("/produit/<int:produit_id>")
def voir_produit(produit_id):
    produit = Produit.query.get_or_404(produit_id)
    return render_template("produit.html", produit=produit)


# ---------- Authentification ----------

@app.route("/inscription", methods=["GET", "POST"])
def inscription():
    if request.method == "POST":
        nom = request.form.get("nom_complet", "").strip()
        email = request.form.get("email", "").strip().lower() or None
        telephone = request.form.get("telephone", "").strip()
        ville = request.form.get("ville", "").strip()
        mdp = request.form.get("mot_de_passe", "")

        if not all([nom, telephone, mdp]):
            flash("Le nom, le téléphone et le mot de passe sont obligatoires.", "danger")
            return redirect(url_for("inscription"))

        conditions = [User.telephone == telephone]
        if email:
            conditions.append(User.email == email)
        if User.query.filter(db.or_(*conditions)).first():
            flash("Un compte existe déjà avec ce numéro ou cet email.", "danger")
            return redirect(url_for("inscription"))

        user = User(nom_complet=nom, email=email, telephone=telephone, ville=ville, telephone_verifie=False)
        user.set_password(mdp)
        db.session.add(user)
        db.session.commit()

        ok, erreur = generer_et_envoyer_code(telephone)
        if not ok:
            flash(erreur, "danger")

        session["telephone_en_attente"] = telephone
        flash("Un code de vérification a été envoyé par SMS à ton numéro.", "info")
        return redirect(url_for("verification_sms"))

    return render_template("inscription.html")


@app.route("/verification-sms", methods=["GET", "POST"])
def verification_sms():
    telephone = session.get("telephone_en_attente")
    if not telephone:
        flash("Aucune vérification en attente.", "warning")
        return redirect(url_for("inscription"))

    if request.method == "POST":
        code_saisi = request.form.get("code", "").strip()
        succes, erreur = verifier_code(telephone, code_saisi)

        if succes:
            user = User.query.filter_by(telephone=telephone).first()
            user.telephone_verifie = True
            db.session.commit()

            session.pop("telephone_en_attente", None)
            session["user_id"] = user.id
            flash(f"Numéro vérifié. Bienvenue {user.nom_complet} !", "success")
            return redirect(url_for("accueil"))

        flash(erreur, "danger")

    return render_template("verification_sms.html", telephone=telephone)


@app.route("/verification-sms/renvoyer", methods=["POST"])
def renvoyer_code():
    telephone = session.get("telephone_en_attente")
    if not telephone:
        return redirect(url_for("inscription"))

    ok, erreur = generer_et_envoyer_code(telephone)
    flash(erreur if not ok else "Nouveau code envoyé.", "danger" if not ok else "success")
    return redirect(url_for("verification_sms"))


@app.route("/connexion", methods=["GET", "POST"])
def connexion():
    if request.method == "POST":
        identifiant = request.form.get("identifiant", "").strip().lower()
        mdp = request.form.get("mot_de_passe", "")

        user = User.query.filter((User.email == identifiant) | (User.telephone == identifiant)).first()

        if user and user.check_password(mdp):
            if not user.est_actif:
                flash("Ce compte a été désactivé.", "danger")
                return redirect(url_for("connexion"))

            if not user.telephone_verifie:
                ok, erreur = generer_et_envoyer_code(user.telephone)
                if not ok and "Attends" not in (erreur or ""):
                    flash(erreur, "danger")
                    return redirect(url_for("connexion"))
                session["telephone_en_attente"] = user.telephone
                flash("Ton numéro n'est pas encore vérifié. Un code vient d'être envoyé.", "warning")
                return redirect(url_for("verification_sms"))

            session["user_id"] = user.id
            flash(f"Content de te revoir, {user.nom_complet} !", "success")
            return redirect(request.args.get("next") or url_for("accueil"))

        flash("Email/téléphone ou mot de passe incorrect.", "danger")

    return render_template("connexion.html")


@app.route("/deconnexion")
def deconnexion():
    session.clear()
    flash("Tu es déconnecté(e).", "info")
    return redirect(url_for("accueil"))


# ---------- Espace vendeur ----------

@app.route("/vendre", methods=["GET", "POST"])
@login_required
def publier_produit():
    categories = Categorie.query.all()

    if request.method == "POST":
        titre = request.form.get("titre", "").strip()
        description = request.form.get("description", "").strip()
        prix = request.form.get("prix", type=float)
        stock = request.form.get("stock", type=int, default=1)
        ville = request.form.get("ville", "").strip()
        categorie_id = request.form.get("categorie_id", type=int)

        if not all([titre, prix, categorie_id]):
            flash("Titre, prix et catégorie sont obligatoires.", "danger")
            return redirect(url_for("publier_produit"))

        image_url = None
        fichier = request.files.get("image")
        if fichier and fichier.filename and allowed_file(fichier.filename):
            nom_fichier = secure_filename(f"{datetime.utcnow().timestamp()}_{fichier.filename}")
            os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
            fichier.save(os.path.join(app.config["UPLOAD_FOLDER"], nom_fichier))
            image_url = f"/static/uploads/{nom_fichier}"

        produit = Produit(
            vendeur_id=session["user_id"],
            categorie_id=categorie_id,
            titre=titre,
            description=description,
            prix=prix,
            stock=stock or 1,
            ville=ville,
            image_url=image_url,
            est_valide=False,  # en attente de validation admin
        )
        db.session.add(produit)
        db.session.commit()

        flash("Produit publié ! Il sera visible après validation par l'équipe.", "success")
        return redirect(url_for("mes_produits"))

    return render_template("publier_produit.html", categories=categories)


@app.route("/mes-produits")
@login_required
def mes_produits():
    produits = Produit.query.filter_by(vendeur_id=session["user_id"]).order_by(Produit.date_creation.desc()).all()
    return render_template("mes_produits.html", produits=produits)


@app.route("/mes-ventes")
@login_required
def mes_ventes():
    commandes = (Commande.query.join(Produit)
                 .filter(Produit.vendeur_id == session["user_id"])
                 .order_by(Commande.date_creation.desc()).all())
    return render_template("mes_ventes.html", commandes=commandes)


@app.route("/vente/<int:commande_id>/confirmer", methods=["POST"])
@login_required
def confirmer_reception_paiement(commande_id):
    commande = Commande.query.get_or_404(commande_id)
    if commande.produit.vendeur_id != session["user_id"]:
        flash("Action non autorisée.", "danger")
        return redirect(url_for("mes_ventes"))

    if commande.statut == "paiement_declare":
        commande.statut = "paiement_confirme"
        commande.date_confirmation = datetime.utcnow()
        commande.produit.stock = max(0, commande.produit.stock - commande.quantite)
        db.session.commit()
        flash("Paiement confirmé. Tu peux organiser la livraison.", "success")

    return redirect(url_for("mes_ventes"))


# ---------- Espace acheteur ----------

@app.route("/produit/<int:produit_id>/commander", methods=["POST"])
@login_required
def commander(produit_id):
    produit = Produit.query.get_or_404(produit_id)

    if produit.vendeur_id == session["user_id"]:
        flash("Tu ne peux pas acheter ton propre produit.", "danger")
        return redirect(url_for("voir_produit", produit_id=produit_id))

    quantite = request.form.get("quantite", type=int, default=1)
    if quantite < 1 or quantite > produit.stock:
        flash("Quantité invalide.", "danger")
        return redirect(url_for("voir_produit", produit_id=produit_id))

    prix_total = produit.prix * quantite
    commission = round(prix_total * DEFAULT_COMMISSION_RATE, 2)
    montant_vendeur = prix_total - commission

    commande = Commande(
        acheteur_id=session["user_id"],
        produit_id=produit_id,
        quantite=quantite,
        prix_total=prix_total,
        commission_montant=commission,
        montant_vendeur=montant_vendeur,
    )
    db.session.add(commande)
    db.session.commit()

    return redirect(url_for("paiement", commande_id=commande.id))


@app.route("/commande/<int:commande_id>/paiement", methods=["GET", "POST"])
@login_required
def paiement(commande_id):
    commande = Commande.query.get_or_404(commande_id)
    if commande.acheteur_id != session["user_id"]:
        flash("Action non autorisée.", "danger")
        return redirect(url_for("accueil"))

    numeros = NumeroMarchand.query.filter_by(actif=True).all()

    if request.method == "POST":
        moyen = request.form.get("moyen_paiement")
        reference = request.form.get("reference_paiement", "").strip()

        if not moyen or not reference:
            flash("Indique le moyen de paiement et la référence de transaction.", "danger")
            return redirect(url_for("paiement", commande_id=commande_id))

        commande.moyen_paiement = moyen
        commande.reference_paiement = reference
        commande.statut = "paiement_declare"
        db.session.commit()

        flash("Paiement déclaré ! Le vendeur va confirmer la réception.", "success")
        return redirect(url_for("mes_commandes"))

    return render_template("paiement.html", commande=commande, numeros=numeros)


@app.route("/mes-commandes")
@login_required
def mes_commandes():
    commandes = Commande.query.filter_by(acheteur_id=session["user_id"]).order_by(Commande.date_creation.desc()).all()
    return render_template("mes_commandes.html", commandes=commandes)


# ---------- Espace admin ----------

@app.route("/admin")
@admin_required
def admin_dashboard():
    total_produits = Produit.query.count()
    produits_en_attente = Produit.query.filter_by(est_valide=False).count()
    total_utilisateurs = User.query.count()
    total_commandes = Commande.query.count()
    commission_totale = db.session.query(db.func.sum(Commande.commission_montant)).filter(
        Commande.statut == "paiement_confirme").scalar() or 0

    return render_template("admin_dashboard.html",
                            total_produits=total_produits,
                            produits_en_attente=produits_en_attente,
                            total_utilisateurs=total_utilisateurs,
                            total_commandes=total_commandes,
                            commission_totale=commission_totale)


@app.route("/admin/produits")
@admin_required
def admin_produits():
    filtre = request.args.get("filtre", "attente")
    query = Produit.query
    if filtre == "attente":
        query = query.filter_by(est_valide=False)
    produits = query.order_by(Produit.date_creation.desc()).all()
    return render_template("admin_produits.html", produits=produits, filtre=filtre)


@app.route("/admin/produit/<int:produit_id>/valider", methods=["POST"])
@admin_required
def admin_valider_produit(produit_id):
    produit = Produit.query.get_or_404(produit_id)
    produit.est_valide = True
    db.session.commit()
    flash(f"Produit « {produit.titre} » validé et visible sur la plateforme.", "success")
    return redirect(url_for("admin_produits"))


@app.route("/admin/produit/<int:produit_id>/rejeter", methods=["POST"])
@admin_required
def admin_rejeter_produit(produit_id):
    produit = Produit.query.get_or_404(produit_id)
    produit.est_actif = False
    db.session.commit()
    flash(f"Produit « {produit.titre} » rejeté.", "info")
    return redirect(url_for("admin_produits"))


@app.route("/admin/numeros-marchands", methods=["GET", "POST"])
@admin_required
def admin_numeros_marchands():
    if request.method == "POST":
        operateur = request.form.get("operateur")
        numero = request.form.get("numero", "").strip()
        nom_marchand = request.form.get("nom_marchand", "").strip()

        existant = NumeroMarchand.query.filter_by(operateur=operateur).first()
        if existant:
            existant.numero = numero
            existant.nom_marchand = nom_marchand
        else:
            db.session.add(NumeroMarchand(operateur=operateur, numero=numero, nom_marchand=nom_marchand))
        db.session.commit()
        flash("Numéro marchand mis à jour.", "success")
        return redirect(url_for("admin_numeros_marchands"))

    numeros = NumeroMarchand.query.all()
    return render_template("admin_numeros.html", numeros=numeros)


# ---------- Initialisation ----------

def init_db():
    with app.app_context():
        db.create_all()

        # Catégories de départ
        if Categorie.query.count() == 0:
            for nom, icone in [
                ("Électronique", "📱"), ("Batteries & Énergie", "🔋"),
                ("Mode & Vêtements", "👕"), ("Maison & Cuisine", "🏠"),
                ("Véhicules", "🚗"), ("Autres", "📦"),
            ]:
                db.session.add(Categorie(nom=nom, icone=icone))
            db.session.commit()

        # Compte admin par défaut (à changer immédiatement en production)
        if not User.query.filter_by(est_admin=True).first():
            admin = User(nom_complet="Administrateur", email="admin@marketplace.mg",
                         telephone="0340000000", ville="Antananarivo", est_admin=True,
                         telephone_verifie=True)
            admin.set_password("admin123")
            db.session.add(admin)
            db.session.commit()


if __name__ == "__main__":
    init_db()
    app.run(debug=True, host="0.0.0.0", port=5000)
