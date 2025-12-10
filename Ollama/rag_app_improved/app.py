# app.py - minimal demo integrating report_html into Streamlit
import streamlit as st
import pandas as pd
from report_html import generate_html_report
from sparkline import sparkline_base64
from llm import generate_answer
from utils_pdf import try_convert_to_pdf
import datetime

st.set_page_config(page_title='RAG HTML Report Demo', layout='wide')
st.title('RAG — HTML Report Demo (Ishaan sample)')

# Sample data (you will replace with real parsed 'tests' object)
tests = [
    {'test':'Potassium','full_form':'Serum Potassium','value':3.64,'unit':'mmol/L','ref_low':3.5,'ref_high':5.1,'flag':'LOW','explanation':'Key electrolyte for heart & muscle function','impact':'Low K+ may cause weakness, cramps, arrhythmia'},
    {'test':'ALC','full_form':'Absolute Lymphocyte Count','value':2.66,'unit':'x10^3/µL','ref_low':1.0,'ref_high':3.0,'flag':'SLIGHTLY HIGH','explanation':'Lymphocytes fight infection','impact':'May indicate immune activation or viral illness'},
    {'test':'ANC','full_form':'Absolute Neutrophil Count','value':5.02,'unit':'x10^3/µL','ref_low':2.0,'ref_high':7.0,'flag':'NORMAL','explanation':'First responders to bacterial infections','impact':'Healthy neutrophil activity'},
    {'test':'MPV','full_form':'Mean Platelet Volume','value':14.1,'unit':'fL','ref_low':7.5,'ref_high':12.0,'flag':'HIGH','explanation':'Platelet size indicator','impact':'High MPV suggests inflammation or platelet activation'},
    {'test':'PDW','full_form':'Platelet Distribution Width','value':29.3,'unit':'%','ref_low':9,'ref_high':14.5,'flag':'HIGH','explanation':'Variation in platelet size','impact':'Often reflects inflammation or bone marrow activation'},
    {'test':'Magnesium','full_form':'Serum Magnesium','value':2.4,'unit':'mg/dL','ref_low':1.7,'ref_high':2.2,'flag':'SLIGHTLY LOW','explanation':'Important for nerves & muscles','impact':'Low Mg -> cramps, fatigue'},
    {'test':'RA Factor','full_form':'Rheumatoid Factor','value':7.5,'unit':'IU/mL','ref_low':0,'ref_high':14,'flag':'NORMAL','explanation':'Autoimmune marker','impact':'Negative -> No RA activity'}
]

patterns = ['Pattern suggests iron deficiency features (low iron, high UIBC).','Platelet indices suggest inflammation or marrow response.']
diffs = [{'label':'Iron deficiency likely','confidence':'moderate','notes':'Low serum iron / UIBC pattern with microcytosis.'},
         {'label':'Inflammation likely','confidence':'low','notes':'Elevated platelet indices and MPV.'}]

interpretation = "The profile shows mild electrolyte changes and platelet activation signals. Consider follow-up testing and clinical correlation."

# Generate HTML
html = generate_html_report('Ishaan Singh','ISH-2025-001', datetime.date.today().isoformat(), tests, patterns, diffs, interpretation, history=None)

st.markdown('### HTML Report Preview')
st.components.v1.html(html, height=600, scrolling=True)

st.download_button('⬇️ Download HTML report', html.encode('utf-8'), file_name='ishaan_report.html', mime='text/html')

pdf = try_convert_to_pdf(html)
if pdf:
    st.download_button('⬇️ Download PDF report', pdf, file_name='ishaan_report.pdf', mime='application/pdf')
else:
    st.info('PDF conversion not available in this environment (WeasyPrint not installed).')
