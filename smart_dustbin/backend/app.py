
from flask import Flask
from flask_cors import CORS
from flask_socketio import SocketIO
import os

from models.database    import db, seed_demo_data
from routes.api         import api_bp
from routes.dashboard   import dash_bp
from ml.predictor       import WastePredictor
from ml.route_optimizer import RouteOptimizer


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY                    = os.getenv('SECRET_KEY', 'swms-secret-2024'),
        SQLALCHEMY_DATABASE_URI       = os.getenv('DATABASE_URL', 'sqlite:///smart_waste.db'),
        SQLALCHEMY_TRACK_MODIFICATIONS= False,
    )

    CORS(app)
    sio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')

    db.init_app(app)
    app.register_blueprint(api_bp,  url_prefix='/api')
    app.register_blueprint(dash_bp, url_prefix='/')

    app.sio       = sio
    app.predictor = WastePredictor()
    app.optimizer = RouteOptimizer()

    with app.app_context():
        db.create_all()
        seed_demo_data()

    # ── WebSocket events ─────────────────────
    @sio.on('connect')
    def on_connect():    print('[WS] client connected')
    @sio.on('disconnect')
    def on_disconnect(): print('[WS] client disconnected')

    return app, sio


app, socketio = create_app()

if __name__ == '__main__':
    print('\n' + '='*50)
    print('  Smart Waste Management System')
    print('  Dashboard → http://localhost:5000')
    print('  API       → http://localhost:5000/api/bins')
    print('='*50 + '\n')
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
