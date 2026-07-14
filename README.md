# Bazary — Marketplace en ligne

Plateforme d'achat/vente avec paiement mobile money (Mvola, Orange Money, Airtel Money) et commission automatique pour l'administrateur de la plateforme.

## 🚀 Installation en local (sur ton Mac)

```bash
cd bazary
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Le site sera accessible sur **http://localhost:5000**

Au premier lancement, la base de données `marketplace.db` est créée automatiquement avec :
- 6 catégories de départ (Électronique, Batteries & Énergie, Mode, Maison, Véhicules, Autres)
- Un compte admin : `admin@marketplace.mg` / `admin123` — **change ce mot de passe immédiatement**

## 🔑 Comment ça marche

### Pour un vendeur
1. Créer un compte → "+ Vendre" → remplir le formulaire produit avec photo
2. Le produit reste "en attente" jusqu'à validation par un admin (protection anti-arnaque/spam)
3. Une fois une commande passée, le vendeur voit dans "Mes ventes" quand l'acheteur a déclaré son paiement
4. Le vendeur vérifie sur son téléphone Mvola/Orange/Airtel que l'argent est bien arrivé, puis clique "J'ai reçu le paiement"
5. Le stock se met à jour automatiquement, la commission de la plateforme est comptabilisée

### Pour un acheteur
1. Parcourir/rechercher les produits (pas besoin de compte pour naviguer)
2. Se connecter pour commander
3. Sur la page de paiement : voir le numéro marchand, envoyer l'argent via son téléphone, puis indiquer la référence de transaction reçue par SMS
4. Suivre le statut dans "Mes achats"

### Pour toi (admin)
- `/admin` : tableau de bord (nombre d'utilisateurs, produits, commandes, total des commissions encaissées)
- `/admin/produits` : valider ou rejeter les produits publiés
- `/admin/numeros-marchands` : configurer TES numéros Mvola/Orange Money/Airtel Money qui s'affichent aux acheteurs

## 📲 Vérification du numéro par SMS

À l'inscription (et à la première connexion si le compte n'est pas encore vérifié), un code à 6 chiffres est envoyé par SMS. La personne doit le saisir pour activer son compte. Le code expire après 10 minutes, et il y a une limite de 5 tentatives et un délai de 60 secondes avant de pouvoir redemander un code (anti-spam).

**Mode actuel : simulation.** Le fichier `sms_provider.py` n'envoie pas encore de vrais SMS — il les affiche dans le terminal/les logs du serveur, pour que tu puisses tester tout le parcours sans payer un service SMS pendant le développement.

**Pour activer l'envoi réel de SMS :**
1. Crée un compte chez un fournisseur (ex. [Twilio](https://www.twilio.com), qui couvre Madagascar)
2. Installe le paquet : `pip install twilio`
3. Définis ces variables d'environnement avant de lancer le site :
   ```bash
   export SMS_PROVIDER=twilio
   export TWILIO_ACCOUNT_SID=ton_sid
   export TWILIO_AUTH_TOKEN=ton_token
   export TWILIO_FROM_NUMBER=+1XXXXXXXXXX
   ```
4. Relance l'application — tout le reste fonctionne sans aucune autre modification.

Si tu préfères un fournisseur local malgache (souvent moins cher pour du volume), il suffit d'ajouter une fonction `_envoyer_<nom>()` dans `sms_provider.py` suivant le même modèle que `_envoyer_twilio()`.

## 💰 Sur les paiements mobile money — important

Ce système utilise actuellement un modèle **déclaratif** : l'acheteur indique qu'il a payé et donne une référence, le vendeur confirme la réception après vérification manuelle. C'est volontaire, car une intégration automatique nécessite un **compte marchand officiel** auprès de Telma (Mvola), Orange, et Airtel — ce qui implique des démarches administratives et souvent des frais.

**Une fois que tu auras ce statut marchand**, on pourra brancher une vraie API pour :
- Détecter automatiquement les paiements reçus
- Éviter les fausses déclarations
- Déclencher la confirmation sans action manuelle du vendeur

Le code est structuré pour permettre cet ajout sans tout reconstruire (voir `models.py`, le modèle `Commande` a déjà les champs `moyen_paiement` et `reference_paiement`).

## 🌍 Mettre le site en ligne (pour que tout le monde y accède)

Actuellement le site tourne uniquement sur ta machine. Pour le rendre accessible publiquement, il faut l'héberger. Options simples :

1. **Render.com** (recommandé, gratuit pour démarrer) : connecter ce dossier à un dépôt GitHub, Render détecte `requirements.txt` et lance avec `gunicorn app:app`
2. **Railway.app** : similaire, très simple pour Flask
3. **PythonAnywhere** : bon pour débuter, interface simple

⚠️ Avant la mise en ligne : changer `SECRET_KEY` dans `app.py` (variable d'environnement), et remplacer SQLite par PostgreSQL si tu t'attends à beaucoup de trafic (SQLite convient très bien pour démarrer).

## 📁 Structure du projet

```
bazary/
├── app.py              # Routes et logique principale
├── models.py            # Modèles de base de données
├── requirements.txt
├── templates/            # Pages HTML
└── static/
    ├── css/style.css
    └── uploads/          # Photos des produits
```

## 🔜 Prochaines améliorations possibles

- Messagerie intégrée acheteur/vendeur (au lieu de juste afficher le téléphone)
- Système d'avis/notation des vendeurs
- Notifications SMS automatiques (via une passerelle SMS locale)
- Vraie intégration API mobile money une fois le statut marchand obtenu
- Tableau de bord de revenus détaillé pour chaque vendeur
