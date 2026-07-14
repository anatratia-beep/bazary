"""
Interface d'envoi de SMS — pensée pour être branchée sur un vrai fournisseur
(Twilio, ou une passerelle locale malgache) sans toucher au reste de l'application.

MODE ACTUEL : "console" — le code n'est PAS envoyé par un vrai SMS, il est
seulement affiché dans les logs du serveur (et à l'écran en mode développement)
pour te permettre de tester le flux complet immédiatement.

POUR PASSER EN PRODUCTION :
1. Choisis un fournisseur (voir les deux exemples prêts à l'emploi ci-dessous)
2. Renseigne les variables d'environnement correspondantes
3. Change SMS_PROVIDER="twilio" (ou autre) dans tes variables d'environnement
Aucune autre partie du code n'a besoin d'être modifiée.
"""

import os
import logging

logger = logging.getLogger("sms")
logging.basicConfig(level=logging.INFO)

SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "console")


def envoyer_sms(numero, message):
    """Point d'entrée unique utilisé par le reste de l'application.
    Retourne True si l'envoi a réussi (ou a été simulé), False sinon."""

    if SMS_PROVIDER == "console":
        return _envoyer_console(numero, message)
    elif SMS_PROVIDER == "twilio":
        return _envoyer_twilio(numero, message)
    else:
        logger.error(f"Fournisseur SMS inconnu : {SMS_PROVIDER}")
        return False


def _envoyer_console(numero, message):
    """Mode développement : affiche le SMS au lieu de l'envoyer réellement."""
    logger.info(f"[SMS SIMULÉ] À: {numero} | Message: {message}")
    print(f"\n{'='*50}\n📱 SMS SIMULÉ (mode développement)\nÀ : {numero}\nMessage : {message}\n{'='*50}\n")
    return True


def _envoyer_twilio(numero, message):
    """
    Exemple d'intégration Twilio (fournisseur international, couvre Madagascar).
    Nécessite : pip install twilio
    Variables d'environnement requises :
        TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER
    """
    try:
        from twilio.rest import Client
    except ImportError:
        logger.error("Le paquet 'twilio' n'est pas installé. Fais : pip install twilio")
        return False

    account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
    from_number = os.environ.get("TWILIO_FROM_NUMBER")

    if not all([account_sid, auth_token, from_number]):
        logger.error("Variables d'environnement Twilio manquantes.")
        return False

    numero_normalise = normaliser_numero_mg(numero)

    try:
        client = Client(account_sid, auth_token)
        client.messages.create(body=message, from_=from_number, to=numero_normalise)
        return True
    except Exception as e:
        logger.error(f"Échec envoi Twilio : {e}")
        return False


def normaliser_numero_mg(numero):
    """Convertit un numéro malgache local (034/032/033...) au format international +261."""
    numero = numero.replace(" ", "").replace("-", "")
    if numero.startswith("+261"):
        return numero
    if numero.startswith("0"):
        return "+261" + numero[1:]
    if numero.startswith("261"):
        return "+" + numero
    return numero
