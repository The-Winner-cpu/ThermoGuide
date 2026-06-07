# pdf_generator.py — Génération PDF ThermoGuide
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.enums import TA_CENTER
from io import BytesIO
from datetime import datetime
import json

BLEU=colors.HexColor('#2C7BE5'); BLEU_D=colors.HexColor('#1a4fa0')
VERT=colors.HexColor('#00b894'); ORANGE=colors.HexColor('#e67e22')
ROUGE=colors.HexColor('#e74c3c'); GRIS_BG=colors.HexColor('#f8f9fa')
GRIS_T=colors.HexColor('#444444')

def _coul(n): return {'vert':VERT,'orange':ORANGE,'rouge':ROUGE,'urgence':colors.HexColor('#c0392b')}.get(n,BLEU)
def _label(n): return {'vert':' NORMAL','orange':' FIÈVRE MODÉRÉE','rouge':' FIÈVRE ÉLEVÉE','urgence':' URGENCE'}.get(n,n.upper())

def generer_rapport_pdf(consultation, patient, medecin):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=2*cm, leftMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    def s(name, **kw): return ParagraphStyle(name, parent=styles['Normal'], **kw)
    sT = s('T', fontSize=20, fontName='Helvetica-Bold', textColor=BLEU_D, alignment=TA_CENTER, spaceAfter=3)
    sSl= s('Sl',fontSize=9,  fontName='Helvetica-Oblique', textColor=colors.HexColor('#888888'), alignment=TA_CENTER)
    sDi= s('Di',fontSize=8,  fontName='Helvetica-Oblique', textColor=ROUGE, alignment=TA_CENTER)
    sSe= s('Se',fontSize=11, fontName='Helvetica-Bold', textColor=BLEU, spaceBefore=10, spaceAfter=5)
    sB = s('B', fontSize=9,  fontName='Helvetica', textColor=GRIS_T, spaceAfter=3, leading=13)
    sAl= s('Al',fontSize=12, fontName='Helvetica-Bold', textColor=colors.white, alignment=TA_CENTER)
    sPi= s('Pi',fontSize=7,  fontName='Helvetica-Oblique', textColor=colors.HexColor('#999999'), alignment=TA_CENTER)
    E=[]
    E.append(Paragraph("ThermoGuide", sT))
    E.append(Paragraph("Where Every Decision is a Winner.", sSl))
    E.append(Spacer(1,4))
    E.append(HRFlowable(width='100%', thickness=2, color=BLEU, spaceAfter=5))
    E.append(Paragraph(" Ce rapport est une aide au diagnostic et ne remplace pas l'avis médical d'un professionnel de santé.", sDi))
    E.append(Spacer(1,8))
    date_str = consultation.get('date_heure_fr', consultation.get('date_heure','')[:16])
    t1 = Table([
        ['Médecin :', f"Dr {medecin['prenom']} {medecin['nom']}", 'Spécialité :', medecin.get('specialite','')],
        ['Date :', date_str, 'N° :', str(consultation['id'])],
        ['Mode :', consultation.get('mode_saisie','manuel').capitalize(), '', ''],
    ], colWidths=[3.2*cm,5.8*cm,3.5*cm,4.5*cm])
    t1.setStyle(TableStyle([('FONTNAME',(0,0),(-1,-1),'Helvetica'),('FONTNAME',(0,0),(0,-1),'Helvetica-Bold'),
        ('FONTNAME',(2,0),(2,-1),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9),('TEXTCOLOR',(0,0),(-1,-1),GRIS_T),
        ('ROWBACKGROUNDS',(0,0),(-1,-1),[GRIS_BG,colors.white]),
        ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LEFTPADDING',(0,0),(-1,-1),6)]))
    E.append(t1); E.append(Spacer(1,6))
    E.append(Paragraph("👤 Identité du Patient", sSe))
    t2 = Table([
        ['Nom complet :', patient.get('nom_complet',''), 'Âge :', f"{patient.get('age','')} ans"],
        ['Naissance :', patient.get('date_naissance_fr', patient.get('date_naissance','')), 'Sexe :', 'Féminin' if patient.get('sexe')=='F' else 'Masculin'],
        ['Poids :', f"{patient.get('poids','')} kg" if patient.get('poids') else 'Non renseigné', 'Groupe :', patient.get('groupe_sanguin','—') or '—'],
        ['Antécédents :', patient.get('antecedents_medicaux','Aucun') or 'Aucun', '', ''],
        ['Allergies :', patient.get('allergies_medicamenteuses','Aucune') or 'Aucune', '', ''],
        ['Chroniques :', patient.get('maladies_chroniques','Aucune') or 'Aucune', '', ''],
    ], colWidths=[3.2*cm,5.8*cm,3.5*cm,4.5*cm])
    t2.setStyle(TableStyle([('FONTNAME',(0,0),(-1,-1),'Helvetica'),('FONTNAME',(0,0),(0,-1),'Helvetica-Bold'),
        ('FONTNAME',(2,0),(2,-1),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9),('TEXTCOLOR',(0,0),(-1,-1),GRIS_T),
        ('ROWBACKGROUNDS',(0,0),(-1,-1),[GRIS_BG,colors.white]),
        ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LEFTPADDING',(0,0),(-1,-1),6),
        ('SPAN',(1,3),(3,3)),('SPAN',(1,4),(3,4)),('SPAN',(1,5),(3,5))]))
    E.append(t2); E.append(Spacer(1,6))
    E.append(Paragraph(" Température & Niveau d'Alerte", sSe))
    cl = _coul(consultation.get('niveau_alerte','vert'))
    tA = Table([[Paragraph(f"Température : {consultation.get('temperature','')}°C", sAl),
                 Paragraph(_label(consultation.get('niveau_alerte','vert')), sAl)]],
               colWidths=[8.5*cm,8.5*cm])
    tA.setStyle(TableStyle([('BACKGROUND',(0,0),(0,0),BLEU),('BACKGROUND',(1,0),(1,0),cl),
        ('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
    E.append(tA); E.append(Spacer(1,6))
    for titre, champ in [(" Symptômes Observés",''),(" Diagnostics Suggérés",'diagnostic_suggere'),
                         (" Posologie Antipyrétique",'dose_antipyretique'),
                         (" Examens Complémentaires",'examens_suggeres'),
                         (" Recommandations",'recommandations'),(" Conduite à Tenir",'conduite_a_tenir')]:
        E.append(Paragraph(titre, sSe))
        if champ == '':
            try: syms = json.loads(consultation.get('symptomes_coches','[]'))
            except: syms = consultation.get('symptomes_liste',[])
            for s_ in (syms or ['Aucun symptôme']): E.append(Paragraph(f"• {s_}", sB))
        else:
            for l in (consultation.get(champ,'') or '').split('\n'):
                if l.strip(): E.append(Paragraph(l.strip(), sB))
    E.append(Spacer(1,12))
    E.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#dddddd')))
    E.append(Spacer(1,4))
    E.append(Paragraph(" Ce rapport est une aide au diagnostic et ne remplace pas l'avis médical d'un professionnel de santé qualifié. ThermoGuide — Where Every Decision is a Winner.", sPi))
    E.append(Paragraph(f"Rapport généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')} | ThermoGuide v1.0", sPi))
    doc.build(E)
    buf.seek(0)
    return buf.getvalue()
