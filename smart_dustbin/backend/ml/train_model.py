"""
================================================================
 ml/train_model.py — Standalone Training Script
================================================================
 Usage:
   cd backend
   python ml/train_model.py
================================================================
"""
import sys, os, random, pickle
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import numpy as np
from datetime import datetime, timedelta
from sklearn.linear_model    import LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics         import r2_score, mean_squared_error


def generate_data(n_bins=6, days=30):
    """Realistic synthetic fill-level time series."""
    X, y = [], []
    base = datetime.utcnow() - timedelta(days=days)
    for b in range(n_bins):
        fill = random.uniform(5, 25)
        mult = random.uniform(0.8, 1.6)
        for h in range(days * 24):
            t   = base + timedelta(hours=h)
            hour, dow = t.hour, t.weekday()
            if   7  <= hour <= 12: rate = random.uniform(1.5,3.5)*mult
            elif 12 <= hour <= 18: rate = random.uniform(2.0,4.5)*mult
            elif 18 <= hour <= 22: rate = random.uniform(1.0,2.5)*mult
            else:                  rate = random.uniform(0.1,0.8)*mult
            if dow >= 5: rate *= 1.4
            prev = fill
            fill = min(100, fill + rate)
            if fill >= 80: fill = random.uniform(0, 8)
            X.append([hour, dow, prev, rate])
            y.append(fill)
    return np.array(X), np.array(y)


def train():
    print('='*50)
    print('  Smart Waste ML — Training')
    print('='*50)

    # Try DB first, fall back to synthetic
    X, y = None, None
    try:
        from app import create_app
        from models.database import BinReading
        app, _ = create_app()
        with app.app_context():
            recs = BinReading.query.order_by(BinReading.timestamp).all()
            if len(recs) >= 50:
                print(f'Using {len(recs)} real DB readings')
                _X, _y = [], []
                for i, r in enumerate(recs[1:], 1):
                    prev = recs[i-1]
                    dt = (r.timestamp-prev.timestamp).total_seconds()/3600
                    rt = (r.fill_pct-prev.fill_pct)/dt if dt>0 else 0
                    _X.append([r.timestamp.hour, r.timestamp.weekday(), prev.fill_pct, rt])
                    _y.append(r.fill_pct)
                X, y = np.array(_X), np.array(_y)
    except Exception as e:
        print(f'DB unavailable ({e}), using synthetic data')

    if X is None:
        print('Generating synthetic training data...')
        X, y = generate_data()
        print(f'Generated {len(X)} samples')

    Xtr,Xte,ytr,yte = train_test_split(X, y, test_size=0.2, random_state=42)
    model = LinearRegression()
    model.fit(Xtr, ytr)

    ypred = model.predict(Xte)
    r2   = r2_score(yte, ypred)
    rmse = float(np.sqrt(mean_squared_error(yte, ypred)))
    print(f'\nR²   = {r2:.4f}')
    print(f'RMSE = {rmse:.2f}%')
    print('\nCoefficients:')
    for name, coef in zip(['hour','dow','fill','rate'], model.coef_):
        print(f'  {name:8s}: {coef:+.4f}')
    print(f'  intercept: {model.intercept_:+.4f}')

    os.makedirs('ml', exist_ok=True)
    path = 'ml/waste_model.pkl'
    with open(path,'wb') as f: pickle.dump(model, f)
    print(f'\n✅ Saved → {path}')

    # Quick sanity check
    test = np.array([[14, 1, 60.0, 2.5]])
    p = model.predict(test)[0]
    print(f'\nSample: hour=14, dow=Tue, fill=60%, rate=2.5%/h → pred={p:.1f}%')
    return {'r2': round(r2,3), 'rmse': round(rmse,2)}


if __name__ == '__main__':
    m = train()
    print('\n' + ('✅ Good model' if m['r2']>=0.8 else '⚠ Low R² — collect more data'))
