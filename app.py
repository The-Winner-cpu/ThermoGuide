# app.py — Application Flask principale ThermoGuide
import os, json, random
from datetime import datetime, date
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, send_file)
from io import BytesIO
from functools import wraps

from database import (get_db, init_db, peupler_base_de_donnees,
                      check_password, hash_password,
                      format_patient, format_consultation, calcul_age)
from diagnostic_engine import analyser_diagnostic, obtenir_seuil_fievre
from pdf_generator import generer_rapport_pdf

app = Flask(__name__)
app.secret_key = 'thermoguide_secret_2024'

init_db()
peupler_base_de_donnees()

@app.template_filter('from_json')
def from_json_filter(s):
    try: return json.loads(s)
    except: return []

@app.context_processor
def inject_globals():
    return {'now': datetime.now, 'session': session}

def login_requis(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'medecin_id' not in session:
            flash("Veuillez vous connecter.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

# ── AUTH ──
@app.route('/')
def index():
    return redirect(url_for('dashboard') if 'medecin_id' in session else url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'medecin_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        mdp   = request.form.get('mot_de_passe', '').strip()
        conn  = get_db()
        med   = conn.execute("SELECT * FROM medecins WHERE email=?", (email,)).fetchone()
        conn.close()
        if med and check_password(mdp, med['mot_de_passe']):
            session['medecin_id']  = med['id']
            session['medecin_nom'] = f"Dr {med['prenom']} {med['nom']}"
            flash(f"Bienvenue, Dr {med['prenom']} {med['nom']} !", "success")
            return redirect(url_for('dashboard'))
        flash("Email ou mot de passe incorrect.", "error")
    return render_template('login.html')

@app.route('/inscription', methods=['GET', 'POST'])
def inscription():
    if 'medecin_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        f          = request.form
        prenom     = f.get('prenom', '').strip().capitalize()
        nom        = f.get('nom', '').strip().upper()
        email      = f.get('email', '').strip().lower()
        specialite = f.get('specialite', 'Médecine générale')
        mdp        = f.get('mot_de_passe', '')
        conf       = f.get('confirmer_mdp', '')
        if not all([prenom, nom, email, mdp]):
            flash("Tous les champs obligatoires doivent être remplis.", "error")
        elif mdp != conf:
            flash("Les mots de passe ne correspondent pas.", "error")
        elif len(mdp) < 6:
            flash("Le mot de passe doit contenir au moins 6 caractères.", "error")
        else:
            conn = get_db()
            existant = conn.execute("SELECT id FROM medecins WHERE email=?", (email,)).fetchone()
            if existant:
                flash("Cette adresse e-mail est déjà utilisée.", "error")
                conn.close()
            else:
                conn.execute("INSERT INTO medecins (nom,prenom,email,mot_de_passe,specialite) VALUES (?,?,?,?,?)",
                             (nom, prenom, email, hash_password(mdp), specialite))
                conn.commit()
                mid = conn.execute("SELECT id FROM medecins WHERE email=?", (email,)).fetchone()['id']
                conn.close()
                session['medecin_id']  = mid
                session['medecin_nom'] = f"Dr {prenom} {nom}"
                flash(f"Bienvenue Dr {prenom} {nom} ! Compte créé avec succès.", "success")
                return redirect(url_for('dashboard'))
    return render_template('inscription.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("Vous avez été déconnecté.", "info")
    return redirect(url_for('login'))

# ── DASHBOARD ──
@app.route('/dashboard')
@login_requis
def dashboard():
    conn      = get_db()
    mid       = session['medecin_id']
    today_str = date.today().isoformat()
    consultations_jour_raw = conn.execute("""
        SELECT c.*, p.nom, p.prenom FROM consultations c
        JOIN patients p ON p.id = c.patient_id
        WHERE c.medecin_id=? AND date(c.date_heure)=?
        ORDER BY c.date_heure DESC
    """, (mid, today_str)).fetchall()
    consultations_jour = []
    for row in consultations_jour_raw:
        d = format_consultation(row)
        d['patient_nom_complet'] = f"{row['prenom']} {row['nom']}"
        d['patient_id'] = row['patient_id']
        consultations_jour.append(d)
    alertes             = [c for c in consultations_jour if c['niveau_alerte'] in ['rouge','urgence']]
    patients_raw        = conn.execute("SELECT * FROM patients WHERE medecin_id=? ORDER BY nom", (mid,)).fetchall()
    patients            = [format_patient(p) for p in patients_raw]
    total_patients      = conn.execute("SELECT COUNT(*) FROM patients WHERE medecin_id=?", (mid,)).fetchone()[0]
    total_consultations = conn.execute("SELECT COUNT(*) FROM consultations WHERE medecin_id=?", (mid,)).fetchone()[0]
    conn.close()
    return render_template('dashboard.html',
        consultations_jour=consultations_jour, patients=patients,
        alertes=alertes, total_patients=total_patients,
        total_consultations=total_consultations)

# ── PATIENTS ──
@app.route('/patients')
@login_requis
def liste_patients():
    mid  = session['medecin_id']
    q    = request.args.get('q', '').strip()
    conn = get_db()
    if q:
        rows = conn.execute("""SELECT * FROM patients WHERE medecin_id=?
            AND (nom LIKE ? OR prenom LIKE ?) ORDER BY nom, prenom""",
            (mid, f'%{q}%', f'%{q}%')).fetchall()
    else:
        rows = conn.execute("SELECT * FROM patients WHERE medecin_id=? ORDER BY nom, prenom", (mid,)).fetchall()
    conn.close()
    return render_template('liste_patients.html', patients=[format_patient(p) for p in rows], recherche=q)

@app.route('/patients/nouveau', methods=['GET','POST'])
@login_requis
def nouveau_patient():
    if request.method == 'POST':
        try:
            f     = request.form
            poids = float(f.get('poids')) if f.get('poids') else None
            conn  = get_db()
            conn.execute("""INSERT INTO patients
                (nom,prenom,date_naissance,sexe,poids,groupe_sanguin,
                 antecedents_medicaux,allergies_medicamenteuses,maladies_chroniques,medecin_id)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (f.get('nom','').upper(), f.get('prenom','').capitalize(),
                 f.get('date_naissance'), f.get('sexe'), poids,
                 f.get('groupe_sanguin') or None,
                 f.get('antecedents_medicaux',''), f.get('allergies_medicamenteuses',''),
                 f.get('maladies_chroniques',''), session['medecin_id']))
            pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.commit(); conn.close()
            flash("Patient créé avec succès.", "success")
            return redirect(url_for('profil_patient', patient_id=pid))
        except Exception as e:
            flash(f"Erreur : {e}", "error")
    return render_template('patient_new.html', patient=None)

@app.route('/patients/<int:patient_id>')
@login_requis
def profil_patient(patient_id):
    conn    = get_db()
    row     = conn.execute("SELECT * FROM patients WHERE id=? AND medecin_id=?",
                           (patient_id, session['medecin_id'])).fetchone()
    if not row: conn.close(); return redirect(url_for('liste_patients'))
    patient      = format_patient(row)
    consults_raw = conn.execute("SELECT * FROM consultations WHERE patient_id=? ORDER BY date_heure DESC",
                                (patient_id,)).fetchall()
    consultations = [format_consultation(c) for c in consults_raw]
    hist = conn.execute("SELECT temperature, date_heure FROM historique_temperatures WHERE patient_id=? ORDER BY date_heure",
                        (patient_id,)).fetchall()
    conn.close()
    temps_data   = [{'date': h['date_heure'][:16].replace('T',' '), 'temperature': h['temperature']} for h in hist]
    seuil_fievre = obtenir_seuil_fievre(patient['age'])
    return render_template('patient_profile.html',
        patient=patient, consultations=consultations,
        temps_data=json.dumps(temps_data), seuil_fievre=seuil_fievre)

@app.route('/patients/<int:patient_id>/modifier', methods=['GET','POST'])
@login_requis
def modifier_patient(patient_id):
    conn    = get_db()
    row     = conn.execute("SELECT * FROM patients WHERE id=? AND medecin_id=?",
                           (patient_id, session['medecin_id'])).fetchone()
    if not row: conn.close(); return redirect(url_for('liste_patients'))
    patient = format_patient(row)
    if request.method == 'POST':
        try:
            f     = request.form
            poids = float(f.get('poids')) if f.get('poids') else None
            conn.execute("""UPDATE patients SET nom=?,prenom=?,date_naissance=?,sexe=?,poids=?,
                groupe_sanguin=?,antecedents_medicaux=?,allergies_medicamenteuses=?,maladies_chroniques=?
                WHERE id=?""",
                (f.get('nom','').upper(), f.get('prenom','').capitalize(),
                 f.get('date_naissance'), f.get('sexe'), poids,
                 f.get('groupe_sanguin') or None,
                 f.get('antecedents_medicaux',''), f.get('allergies_medicamenteuses',''),
                 f.get('maladies_chroniques',''), patient_id))
            conn.commit(); conn.close()
            flash("Dossier mis à jour.", "success")
            return redirect(url_for('profil_patient', patient_id=patient_id))
        except Exception as e:
            flash(f"Erreur : {e}", "error")
    conn.close()
    return render_template('patient_new.html', patient=patient)

# ── CONSULTATIONS ──
@app.route('/consultation/nouvelle')
@login_requis
def nouvelle_consultation():
    mid           = session['medecin_id']
    conn          = get_db()
    patients_raw  = conn.execute("SELECT * FROM patients WHERE medecin_id=? ORDER BY nom", (mid,)).fetchall()
    patients      = [format_patient(p) for p in patients_raw]
    symptomes_raw = conn.execute("SELECT * FROM symptomes ORDER BY categorie, nom").fetchall()
    symptomes_par_categorie = {}
    for s in symptomes_raw:
        cat = s['categorie']
        if cat not in symptomes_par_categorie:
            symptomes_par_categorie[cat] = []
        symptomes_par_categorie[cat].append(dict(s))
    conn.close()
    pid                 = request.args.get('patient_id')
    patient_selectionne = next((p for p in patients if str(p['id']) == str(pid)), None) if pid else None
    return render_template('consultation.html',
        patients=patients, patient_selectionne=patient_selectionne,
        symptomes_par_categorie=symptomes_par_categorie)

@app.route('/consultation/soumettre', methods=['POST'])
@login_requis
def soumettre_consultation():
    mid = session['medecin_id']
    try:
        f              = request.form
        patient_id     = int(f.get('patient_id'))
        temperature    = float(f.get('temperature'))
        mode_saisie    = f.get('mode_saisie', 'manuel')
        symptome_libre = f.get('symptome_libre','').strip()
        symptomes_ids  = [int(s) for s in f.getlist('symptomes') if s.isdigit()]
        conn    = get_db()
        patient = format_patient(conn.execute("SELECT * FROM patients WHERE id=? AND medecin_id=?",
                                              (patient_id, mid)).fetchone())
        syms_noms = [row['nom'] for row in conn.execute(
            f"SELECT nom FROM symptomes WHERE id IN ({','.join('?'*len(symptomes_ids)) or '0'})",
            symptomes_ids).fetchall()] if symptomes_ids else []
        if symptome_libre:
            syms_noms.append(f"Autre : {symptome_libre}")
        resultat = analyser_diagnostic(
            temperature=temperature, symptomes_ids=symptomes_ids,
            patient_age=patient['age'], patient_poids=patient['poids'],
            patient_sexe=patient['sexe'], antecedents=patient['antecedents_medicaux'],
            allergies=patient['allergies_medicamenteuses'],
            maladies_chroniques=patient['maladies_chroniques'])
        conn.execute("""INSERT INTO consultations
            (patient_id,medecin_id,temperature,mode_saisie,symptomes_coches,
             diagnostic_suggere,recommandations,conduite_a_tenir,
             dose_antipyretique,examens_suggeres,niveau_alerte)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (patient_id, mid, temperature, mode_saisie, json.dumps(syms_noms),
             resultat['diagnostic_texte'], resultat['recommandations'],
             resultat['conduite_a_tenir'], resultat['dose_antipyretique'],
             resultat['examens_suggeres'], resultat['niveau_alerte']))
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO historique_temperatures (patient_id, consultation_id, temperature) VALUES (?,?,?)",
                     (patient_id, cid, temperature))
        conn.commit(); conn.close()
        return redirect(url_for('resultat_diagnostic', consultation_id=cid))
    except Exception as e:
        flash(f"Erreur : {e}", "error")
        return redirect(url_for('nouvelle_consultation'))

@app.route('/consultation/<int:consultation_id>/resultat')
@login_requis
def resultat_diagnostic(consultation_id):
    conn         = get_db()
    row          = conn.execute("SELECT * FROM consultations WHERE id=? AND medecin_id=?",
                                (consultation_id, session['medecin_id'])).fetchone()
    if not row: conn.close(); return redirect(url_for('dashboard'))
    consultation = format_consultation(row)
    patient      = format_patient(conn.execute("SELECT * FROM patients WHERE id=?",
                                               (row['patient_id'],)).fetchone())
    conn.close()
    diagnostics = []
    if consultation.get('diagnostic_suggere'):
        for ligne in consultation['diagnostic_suggere'].split('\n'):
            l = ligne.strip().lstrip('• ')
            if l: diagnostics.append(l)
    return render_template('diagnostic_result.html',
        consultation=consultation, patient=patient, diagnostics=diagnostics)

@app.route('/historique')
@login_requis
def historique_consultations():
    conn = get_db()
    rows = conn.execute("""
        SELECT c.*, p.nom, p.prenom FROM consultations c
        JOIN patients p ON p.id = c.patient_id
        WHERE c.medecin_id=? ORDER BY c.date_heure DESC
    """, (session['medecin_id'],)).fetchall()
    conn.close()
    consultations = []
    for row in rows:
        d = format_consultation(row)
        d['patient_nom_complet'] = f"{row['prenom']} {row['nom']}"
        d['patient_id'] = row['patient_id']
        consultations.append(d)
    return render_template('history.html', consultations=consultations)

# ── PDF ──
@app.route('/consultation/<int:consultation_id>/pdf')
@login_requis
def telecharger_pdf(consultation_id):
    conn         = get_db()
    row          = conn.execute("SELECT * FROM consultations WHERE id=? AND medecin_id=?",
                                (consultation_id, session['medecin_id'])).fetchone()
    if not row: conn.close(); return redirect(url_for('dashboard'))
    consultation = format_consultation(row)
    patient      = format_patient(conn.execute("SELECT * FROM patients WHERE id=?", (row['patient_id'],)).fetchone())
    medecin      = dict(conn.execute("SELECT * FROM medecins WHERE id=?", (session['medecin_id'],)).fetchone())
    conn.close()
    try:
        pdf_bytes = generer_rapport_pdf(consultation, patient, medecin)
        nom = f"ThermoGuide_{patient['nom']}_{consultation['date_heure'][:10]}.pdf"
        return send_file(BytesIO(pdf_bytes), mimetype='application/pdf',
                         as_attachment=True, download_name=nom)
    except Exception as e:
        flash(f"Erreur PDF : {e}", "error")
        return redirect(url_for('resultat_diagnostic', consultation_id=consultation_id))

# ── API ESP32 WiFi (simulation random) ──
@app.route('/api/esp32/temperature')
@login_requis
def api_esp32_temperature():
    # Génère une température aléatoire entre 36.00 et 42.00
    # À remplacer plus tard par la vraie valeur reçue de l'ESP32 via WiFi
    temp = round(random.uniform(36.00, 42.00), 2)
    return jsonify({'temperature': temp, 'disponible': True})

# ── LANCEMENT ──
if __name__ == '__main__':
    print("=" * 52)
    print("   ThermoGuide — Where Every Decision is a Winner")
    print("=" * 52)
    print("  ➜  http://localhost:5000")
    print("=" * 52)
    app.run(debug=True, host='0.0.0.0', port=5000)
