from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

# Taux de commission par défaut (5%) - modifiable depuis l'admin
DEFAULT_COMMISSION_RATE = 0.05


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    nom_complet = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=True)
    telephone = db.Column(db.String(30), unique=True, nullable=False)
    mot_de_passe_hash = db.Column(db.String(255), nullable=False)
    ville = db.Column(db.String(100))
    est_admin = db.Column(db.Boolean, default=False)
    est_actif = db.Column(db.Boolean, default=True)
    telephone_verifie = db.Column(db.Boolean, default=False)
    date_inscription = db.Column(db.DateTime, default=datetime.utcnow)

    produits = db.relationship("Produit", backref="vendeur", lazy=True)

    def set_password(self, mot_de_passe):
        self.mot_de_passe_hash = generate_password_hash(mot_de_passe)

    def check_password(self, mot_de_passe):
        return check_password_hash(self.mot_de_passe_hash, mot_de_passe)


class Categorie(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), unique=True, nullable=False)
    icone = db.Column(db.String(10), default="📦")

    produits = db.relationship("Produit", backref="categorie", lazy=True)


class Produit(db.Model):
    __tablename__ = "produits"

    id = db.Column(db.Integer, primary_key=True)
    vendeur_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    categorie_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    titre = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    prix = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, default=1)
    ville = db.Column(db.String(100))
    image_url = db.Column(db.String(300))
    est_valide = db.Column(db.Boolean, default=False)   # validation admin
    est_actif = db.Column(db.Boolean, default=True)
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)

    commandes = db.relationship("Commande", backref="produit", lazy=True)


class Commande(db.Model):
    __tablename__ = "commandes"

    id = db.Column(db.Integer, primary_key=True)
    acheteur_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    produit_id = db.Column(db.Integer, db.ForeignKey("produits.id"), nullable=False)
    quantite = db.Column(db.Integer, default=1)
    prix_total = db.Column(db.Float, nullable=False)
    commission_montant = db.Column(db.Float, nullable=False)
    montant_vendeur = db.Column(db.Float, nullable=False)

    # Statuts: en_attente_paiement -> paiement_declare -> paiement_confirme -> livree | annulee
    statut = db.Column(db.String(30), default="en_attente_paiement")

    moyen_paiement = db.Column(db.String(20))   # mvola, orange_money, airtel_money
    reference_paiement = db.Column(db.String(100))
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    date_confirmation = db.Column(db.DateTime)

    acheteur = db.relationship("User", foreign_keys=[acheteur_id])


class CodeVerification(db.Model):
    """Codes OTP envoyés par SMS pour vérifier un numéro de téléphone."""
    __tablename__ = "codes_verification"

    id = db.Column(db.Integer, primary_key=True)
    telephone = db.Column(db.String(30), nullable=False, index=True)
    code = db.Column(db.String(6), nullable=False)
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    date_expiration = db.Column(db.DateTime, nullable=False)
    tentatives = db.Column(db.Integer, default=0)
    utilise = db.Column(db.Boolean, default=False)


class NumeroMarchand(db.Model):
    """Numéros marchands de la plateforme pour chaque opérateur mobile money."""
    __tablename__ = "numeros_marchands"

    id = db.Column(db.Integer, primary_key=True)
    operateur = db.Column(db.String(20), unique=True, nullable=False)  # mvola, orange_money, airtel_money
    numero = db.Column(db.String(30), nullable=False)
    nom_marchand = db.Column(db.String(100))
    actif = db.Column(db.Boolean, default=True)
