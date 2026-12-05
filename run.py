from app import create_app

app = create_app()

if __name__ == "__main__":
    # host="0.0.0.0" permet à l'ESP32 et au module AI d'atteindre Flask sur le réseau
    app.run(host="0.0.0.0", port=5000, debug=True)