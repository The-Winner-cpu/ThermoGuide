# diagnostic_engine.py — Moteur de diagnostic ThermoGuide
from database import get_db

def obtenir_seuil_fievre(age):
    if age < 0.25:  return 38.0
    elif age < 5:   return 38.5
    elif age < 15:  return 39.0
    elif age < 65:  return 39.5
    else:           return 38.5

def obtenir_niveau_alerte(temperature, age):
    seuil = obtenir_seuil_fievre(age)
    if temperature < 37.5:   return 'vert',    'Température normale'
    elif temperature < seuil: return 'orange',  "Fièvre modérée — surveiller l'évolution"
    elif temperature < 40.0: return 'rouge',   'Fièvre élevée — consultation urgente'
    else:                     return 'urgence', 'Hyperthermie grave — hospitalisation immédiate'

def calculer_dose_antipyretique(poids, age, allergies):
    if not poids or poids <= 0:
        return "Poids non renseigné — consulter un médecin pour la posologie."
    al = (allergies or '').lower()
    res = []
    para_ci = any(m in al for m in ['paracétamol','paracetamol','doliprane','efferalgan'])
    if not para_ci:
        dp = min(round(15*poids), 1000); dm = min(round(60*poids), 4000)
        res.append(f" Paracétamol : {dp:.0f} mg toutes les 6h (max {dm:.0f} mg/jour)")
    else:
        res.append(" Paracétamol : CONTRE-INDIQUÉ (allergie notée dans le dossier)")
    ibu_ci = any(m in al for m in ['ibuprofène','ibuprofene','ibuprofen','advil','nurofen'])
    if age >= 0.25 and not ibu_ci:
        di = min(round(10*poids), 400); dm2 = min(round(30*poids), 1200)
        res.append(f" Ibuprofène : {di:.0f} mg toutes les 8h (max {dm2:.0f} mg/jour — au repas)")
    elif ibu_ci:
        res.append(" Ibuprofène : CONTRE-INDIQUÉ (allergie notée dans le dossier)")
    elif age < 0.25:
        res.append(" Ibuprofène : CONTRE-INDIQUÉ (nourrisson < 3 mois)")
    if age < 15:
        res.append(" Aspirine : CONTRE-INDIQUÉE chez l'enfant < 15 ans")
    return '\n'.join(res)

def analyser_diagnostic(temperature, symptomes_ids, patient_age, patient_poids,
                         patient_sexe, antecedents, allergies, maladies_chroniques):
    conn = get_db(); c = conn.cursor()
    maladies = c.execute("SELECT id,nom,description,gravite FROM maladies").fetchall()
    ids_set = set(symptomes_ids)
    scores = []
    for m in maladies:
        liaisons = c.execute("""SELECT sm.symptome_id, sm.poids, s.nom
            FROM symptome_maladie sm JOIN symptomes s ON s.id=sm.symptome_id
            WHERE sm.maladie_id=?""", (m['id'],)).fetchall()
        if not liaisons: continue
        score_ok = sum(l['poids'] for l in liaisons if l['symptome_id'] in ids_set)
        score_max = sum(l['poids'] for l in liaisons)
        syms_ok = [l['nom'] for l in liaisons if l['symptome_id'] in ids_set]
        if score_max > 0 and score_ok > 0:
            pct = round((score_ok / score_max) * 100, 1)
            seuil = obtenir_seuil_fievre(patient_age)
            if m['gravite'] == 'urgence' and temperature >= 40:   pct = min(pct*1.2, 100)
            elif m['gravite'] == 'grave' and temperature >= seuil: pct = min(pct*1.1, 100)
            elif m['gravite'] == 'légère' and temperature < 38.5:  pct = min(pct*1.1, 100)
            scores.append({'maladie': m['nom'], 'gravite': m['gravite'],
                           'description': m['description'], 'pourcentage': round(pct,1),
                           'symptomes_correspondants': syms_ok})
    conn.close()
    scores.sort(key=lambda x: x['pourcentage'], reverse=True)
    top3 = scores[:3]
    niveau_alerte, message_alerte = obtenir_niveau_alerte(temperature, patient_age)
    if top3 and top3[0]['gravite'] == 'urgence' and niveau_alerte == 'rouge':
        niveau_alerte = 'urgence'; message_alerte = 'Urgence médicale — hospitalisation immédiate'
    recommandations = _recommandations(top3, niveau_alerte, temperature, patient_age, antecedents, allergies, maladies_chroniques)
    conduite  = _conduite(niveau_alerte, top3)
    examens   = _examens(top3, temperature, patient_age)
    dose      = calculer_dose_antipyretique(patient_poids, patient_age, allergies)
    diag_texte = '\n'.join([f"• {d['maladie']} — {d['pourcentage']}% de correspondance ({d['gravite']})" for d in top3]) \
                 if top3 else "Aucun diagnostic probable avec les symptômes sélectionnés."
    return {'diagnostics': top3, 'diagnostic_texte': diag_texte, 'niveau_alerte': niveau_alerte,
            'message_alerte': message_alerte, 'recommandations': recommandations,
            'conduite_a_tenir': conduite, 'examens_suggeres': examens,
            'dose_antipyretique': dose, 'seuil_fievre': obtenir_seuil_fievre(patient_age)}

def _recommandations(diagnostics, niveau_alerte, temperature, age, antecedents, allergies, maladies_chroniques):
    r = [f"🌡️ Température mesurée : {temperature}°C"]
    msgs = {'vert':' Température normale. Surveillance standard.','orange':' Fièvre modérée. Hydratation recommandée.',
            'rouge':' Fièvre élevée. Antipyrétique recommandé. Réévaluation dans 2h.','urgence':' Température critique. Transfert hospitalier sans délai.'}
    r.append(msgs.get(niveau_alerte,''))
    if diagnostics:
        g = diagnostics[0]['gravite']
        if g == 'urgence':   r.append(" Hospitalisation immédiate.")
        elif g == 'grave':   r.append(" Consultation spécialiste urgente dans les 24h.")
        else:                r.append(" Surveillance à domicile possible.")
    if maladies_chroniques: r.append(f" Pathologies chroniques : {maladies_chroniques}")
    if allergies:           r.append(f" Allergies : {allergies}")
    r += ["💧 Boire abondamment (eau, bouillons)", " Repos strict recommandé"]
    return '\n'.join(r)

def _conduite(niveau_alerte, diagnostics):
    g = diagnostics[0]['gravite'] if diagnostics else 'légère'
    if niveau_alerte == 'urgence' or g == 'urgence':
        return " HOSPITALISATION URGENTE\n• Appeler le SAMU immédiatement\n• Ne pas laisser le patient seul\n• Surveiller les constantes vitales"
    elif niveau_alerte == 'rouge' or g == 'grave':
        return " CONSULTATION URGENTE (24h)\n• Consulter un médecin dans la journée\n• Surveiller toutes les 2-4h\n• Antipyrétique selon la dose calculée"
    elif niveau_alerte == 'orange':
        return " SURVEILLANCE RAPPROCHÉE\n• Surveillance à domicile\n• Réévaluation dans 24-48h\n• Consulter si nouveaux symptômes"
    return " SURVEILLANCE STANDARD\n• Surveillance à domicile\n• Consulter si fièvre > 3 jours"

def _examens(diagnostics, temperature, age):
    e = []
    if not diagnostics: return "Aucun examen spécifique suggéré."
    noms = [d['maladie'].lower() for d in diagnostics]
    if temperature >= 38.0: e += ["• NFS + CRP", "• Hémocultures si fièvre > 39°C"]
    if any('pneumonie' in n or 'bronchite' in n for n in noms): e += ["• Radiographie thoracique","• Saturométrie (SpO2)"]
    if any('méningite' in n for n in noms): e += ["• Scanner cérébral en urgence","• Ponction lombaire","• Bilan biologique complet"]
    if any('septicémie' in n for n in noms): e += ["• Hémocultures (x3)","• Lactate sanguin","• Bilan hépatique et rénal"]
    if any('hépatite' in n for n in noms): e += ["• Bilan hépatique","• Sérologies hépatites A,B,C","• Échographie abdominale"]
    if any('paludisme' in n for n in noms): e += ["• Goutte épaisse + frottis (urgence)","• TDR paludisme"]
    if any('typhoïde' in n for n in noms): e += ["• Hémocultures Salmonella","• Coprocultures","• Sérologie Widal"]
    if any('gastro' in n for n in noms): e += ["• Coprocultures si diarrhée > 3j","• Ionogramme sanguin"]
    return '\n'.join(e) if e else "• NFS + CRP si fièvre persiste\n• Examen clinique approfondi"
