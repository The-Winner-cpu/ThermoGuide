# database.py — Base de données ThermoGuide (sqlite3 natif)
import sqlite3, hashlib, json, os
from datetime import datetime, date

DB_PATH = os.path.join(os.path.dirname(__file__), 'medical.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def hash_password(p): return hashlib.sha256(p.encode()).hexdigest()
def check_password(p, h): return hash_password(p) == h

def init_db():
    conn = get_db(); c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS medecins (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL, prenom TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL, mot_de_passe TEXT NOT NULL,
        specialite TEXT DEFAULT 'Médecine générale', date_creation TEXT DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL, prenom TEXT NOT NULL,
        date_naissance TEXT NOT NULL, sexe TEXT NOT NULL, poids REAL, groupe_sanguin TEXT,
        antecedents_medicaux TEXT DEFAULT '', allergies_medicamenteuses TEXT DEFAULT '',
        maladies_chroniques TEXT DEFAULT '', medecin_id INTEGER NOT NULL REFERENCES medecins(id),
        date_creation TEXT DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS symptomes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL,
        categorie TEXT NOT NULL, description TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS maladies (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL,
        description TEXT DEFAULT '', gravite TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS symptome_maladie (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symptome_id INTEGER NOT NULL REFERENCES symptomes(id),
        maladie_id INTEGER NOT NULL REFERENCES maladies(id), poids INTEGER DEFAULT 3);
    CREATE TABLE IF NOT EXISTS consultations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL REFERENCES patients(id),
        medecin_id INTEGER NOT NULL REFERENCES medecins(id),
        temperature REAL NOT NULL, mode_saisie TEXT DEFAULT 'manuel',
        symptomes_coches TEXT DEFAULT '[]', diagnostic_suggere TEXT DEFAULT '',
        recommandations TEXT DEFAULT '', conduite_a_tenir TEXT DEFAULT '',
        dose_antipyretique TEXT DEFAULT '', examens_suggeres TEXT DEFAULT '',
        niveau_alerte TEXT DEFAULT 'vert', date_heure TEXT DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS historique_temperatures (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL REFERENCES patients(id),
        consultation_id INTEGER REFERENCES consultations(id),
        temperature REAL NOT NULL, date_heure TEXT DEFAULT (datetime('now')));
    """)
    conn.commit(); conn.close()

def peupler_base_de_donnees():
    conn = get_db(); c = conn.cursor()
    if c.execute("SELECT COUNT(*) FROM medecins").fetchone()[0] > 0:
        conn.close(); return
    print("🗄️ Initialisation de la base de données ThermoGuide...")
    c.execute("INSERT INTO medecins (nom,prenom,email,mot_de_passe,specialite) VALUES (?,?,?,?,?)",
              ('Dupont','Jean','admin@medical.com',hash_password('admin123'),'Médecine générale'))
    medecin_id = c.lastrowid
    symptomes = [
        ('Frissons','général','Sensation de froid intense'),
        ('Fatigue intense','général','Épuisement physique et mental'),
        ('Sueurs nocturnes','général','Transpiration excessive la nuit'),
        ("Perte d'appétit",'général','Diminution du désir de manger'),
        ('Perte de poids inexpliquée','général','Amaigrissement sans cause'),
        ('Malaise général','général','Sentiment de mal-être diffus'),
        ('Toux sèche','respiratoire','Toux sans expectoration'),
        ('Toux grasse','respiratoire','Toux avec mucosités'),
        ('Essoufflement','respiratoire','Difficulté à respirer'),
        ('Douleur thoracique','respiratoire','Douleur dans la poitrine'),
        ('Sifflement respiratoire','respiratoire','Bruit sifflant respiratoire'),
        ('Nausées','digestif','Envie de vomir'),
        ('Vomissements','digestif','Rejet gastrique par la bouche'),
        ('Diarrhée','digestif','Selles liquides et fréquentes'),
        ('Douleurs abdominales','digestif','Douleurs dans le ventre'),
        ('Constipation','digestif','Difficulté à aller à la selle'),
        ('Ballonnements','digestif','Gonflement abdominal'),
        ('Maux de tête','neurologique','Douleur crânienne'),
        ('Confusion','neurologique','Désorientation et difficultés cognitives'),
        ('Désorientation','neurologique','Perte de repères'),
        ('Raideur de la nuque','neurologique','Impossibilité de fléchir la tête'),
        ('Convulsions','neurologique','Contractions musculaires involontaires'),
        ('Perte de conscience','neurologique','Perte temporaire de connaissance'),
        ('Éruption cutanée','cutané','Taches ou boutons sur la peau'),
        ('Jaunisse','cutané','Coloration jaune de la peau'),
        ('Pâleur','cutané','Teint anormalement pâle'),
        ('Cyanose (lèvres bleues)','cutané','Coloration bleutée des lèvres'),
    ]
    c.executemany("INSERT INTO symptomes (nom,categorie,description) VALUES (?,?,?)", symptomes)
    rows = c.execute("SELECT id,nom FROM symptomes").fetchall()
    s_ids = {r['nom']: r['id'] for r in rows}
    maladies = [
        ('Infection virale bénigne','Infection virale auto-limitante.','légère',
         [("Fatigue intense",4),("Perte d'appétit",3),("Maux de tête",3),("Malaise général",4),("Frissons",2)]),
        ('Gastro-entérite infectieuse','Inflammation gastro-intestinale.','modérée',
         [("Diarrhée",5),("Vomissements",5),("Douleurs abdominales",4),("Nausées",4),("Fatigue intense",2)]),
        ('Pneumonie','Infection grave des poumons.','grave',
         [("Toux grasse",5),("Essoufflement",5),("Douleur thoracique",4),("Frissons",4),("Fatigue intense",3)]),
        ('Méningite','Inflammation des méninges. Urgence absolue.','urgence',
         [("Raideur de la nuque",5),("Maux de tête",5),("Confusion",4),("Perte de conscience",3),("Convulsions",3)]),
        ('Paludisme','Parasitose transmise par les moustiques.','grave',
         [("Frissons",5),("Sueurs nocturnes",5),("Fatigue intense",4),("Malaise général",3),("Maux de tête",3)]),
        ('Septicémie','Infection bactérienne généralisée. Urgence vitale.','urgence',
         [("Confusion",5),("Frissons",5),("Fatigue intense",4),("Pâleur",3),("Malaise général",4)]),
        ('Bronchite aiguë','Inflammation aiguë des bronches.','modérée',
         [("Toux sèche",5),("Essoufflement",3),("Douleur thoracique",3),("Fatigue intense",2),("Sifflement respiratoire",2)]),
        ('Angine bactérienne','Infection bactérienne de la gorge.','modérée',
         [("Maux de tête",3),("Fatigue intense",3),("Perte d'appétit",3),("Malaise général",2),("Frissons",2)]),
        ('Hépatite','Inflammation du foie.','grave',
         [("Jaunisse",5),("Fatigue intense",4),("Douleurs abdominales",4),("Perte d'appétit",4),("Nausées",3)]),
        ('Typhoïde','Maladie bactérienne systémique.','grave',
         [("Maux de tête",4),("Diarrhée",4),("Éruption cutanée",3),("Fatigue intense",4),("Perte d'appétit",3)]),
    ]
    for nom, desc, gravite, syms in maladies:
        c.execute("INSERT INTO maladies (nom,description,gravite) VALUES (?,?,?)", (nom,desc,gravite))
        mid = c.lastrowid
        for snom, poids in syms:
            if snom in s_ids:
                c.execute("INSERT INTO symptome_maladie (symptome_id,maladie_id,poids) VALUES (?,?,?)",
                          (s_ids[snom], mid, poids))
    patients_demo = [
        ('MARTIN','Sophie','1985-03-15','F',62.0,'A+','Appendicite 2010','Pénicilline','Asthme léger',medecin_id),
        ('BERNARD','Lucas','2015-07-22','M',28.0,'O+','','','',medecin_id),
        ('LEBLANC','Marie','1948-11-03','F',55.0,'B-','Hypertension, diabète type 2','Ibuprofène, aspirine','Hypertension, Diabète type 2',medecin_id),
    ]
    c.executemany("""INSERT INTO patients
        (nom,prenom,date_naissance,sexe,poids,groupe_sanguin,
         antecedents_medicaux,allergies_medicamenteuses,maladies_chroniques,medecin_id)
        VALUES (?,?,?,?,?,?,?,?,?,?)""", patients_demo)
    conn.commit(); conn.close()
    print(" Base de données initialisée !")

def calcul_age(dn):
    born = date.fromisoformat(dn); today = date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))

def format_patient(row):
    d = dict(row)
    d['age'] = calcul_age(d['date_naissance'])
    d['nom_complet'] = f"{d['prenom']} {d['nom']}"
    dn = date.fromisoformat(d['date_naissance'])
    d['date_naissance_fr'] = f"{dn.day:02d}/{dn.month:02d}/{dn.year}"
    return d

def format_consultation(row):
    d = dict(row)
    try: d['symptomes_liste'] = json.loads(d.get('symptomes_coches','[]'))
    except: d['symptomes_liste'] = []
    try:
        dt = datetime.fromisoformat(d['date_heure'])
        d['date_heure_fr'] = dt.strftime('%d/%m/%Y %H:%M')
        d['date_fr']  = dt.strftime('%d/%m/%Y')
        d['heure_fr'] = dt.strftime('%H:%M')
        d['date_heure_obj'] = dt
    except:
        d['date_heure_fr'] = d.get('date_heure','')
        d['date_fr'] = d['heure_fr'] = ''
        d['date_heure_obj'] = None
    return d
