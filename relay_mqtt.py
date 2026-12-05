"""Relais MQTT -> Flask, à lancer sur le Raspberry Pi (ou sur le PC en simulation).

Écoute les messages de l'ESP32 sur le broker MQTT et les transmet à l'application
Flask avec la clé API. Le trafic ESP32 <-> Raspberry Pi reste en MQTT, comme
dans le cahier des charges.

    pip install "paho-mqtt>=2.0" requests

Variables d'environnement :
    ESP32_API_KEY   (obligatoire) la même valeur que dans le .env de Flask
    FLASK_URL       défaut http://127.0.0.1:5000
    MQTT_HOST       défaut 127.0.0.1
    MQTT_PORT       défaut 1883 (8883 si MQTT_CA_CERT est défini)
    MQTT_USER, MQTT_PASSWORD   identifiants du broker (optionnels)
    MQTT_CA_CERT    chemin du certificat CA pour activer TLS (optionnel)
"""
import json
import logging
import os
import sys

import paho.mqtt.client as mqtt
import requests

TOPIC_PRESENCE = "pointage/presence"
TOPIC_STATUS = "pointage/statut"  # signal de vie (ajout au cahier des charges)

ROUTES = {
    TOPIC_PRESENCE: "/api/esp32/presence",
    TOPIC_STATUS: "/api/esp32/heartbeat",
}

API_KEY = os.getenv("ESP32_API_KEY", "")
FLASK_URL = os.getenv("FLASK_URL", "http://127.0.0.1:5000").rstrip("/")
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_CA_CERT = os.getenv("MQTT_CA_CERT", "")
MQTT_PORT = int(os.getenv("MQTT_PORT", 8883 if MQTT_CA_CERT else 1883))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("relay")


def forward(path, payload):
    """Envoie le message à Flask. Un échec est journalisé, jamais bloquant."""
    try:
        r = requests.post(FLASK_URL + path, json=payload,
                          headers={"X-API-Key": API_KEY}, timeout=3)
    except requests.RequestException as e:
        log.warning("Flask injoignable (%s) : %s", path, e)
        return
    if r.ok:
        log.info("%s -> %s %s", path, r.status_code, r.text.strip())
    else:
        log.warning("%s refusé : %s %s", path, r.status_code, r.text.strip())


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        log.error("Connexion au broker refusée : %s", reason_code)
        return
    log.info("Connecté au broker %s:%s", MQTT_HOST, MQTT_PORT)
    # On s'abonne ici pour que l'abonnement soit refait après une reconnexion.
    client.subscribe([(topic, 0) for topic in ROUTES])


def on_message(client, userdata, msg):
    path = ROUTES.get(msg.topic)
    if path is None:
        return
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        log.warning("Message ignoré sur %s : JSON invalide", msg.topic)
        return
    if not isinstance(payload, dict):
        log.warning("Message ignoré sur %s : objet JSON attendu", msg.topic)
        return
    forward(path, payload)


def main():
    if not API_KEY:
        sys.exit("ESP32_API_KEY manquante : définis-la avant de lancer le relais.")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    if MQTT_CA_CERT:
        client.tls_set(ca_certs=MQTT_CA_CERT)
    client.on_connect = on_connect
    client.on_message = on_message

    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    client.loop_forever()  # se reconnecte tout seul si le broker redémarre


if __name__ == "__main__":
    main()
