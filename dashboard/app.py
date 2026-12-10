from pathlib import Path
import json, sys
import pandas as pd
import streamlit as st
import plotly.express as px
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from etl import run as run_annual
from analysis import metrics
from ai_assistant import answer, build_context
st.set_page_config(page_title='India Power Generation Intelligence',layout='wide')
st.title('India | Power Generation & Outage Intelligence')
st.caption('Official CEA/NPP source monitoring • Annual baseline + live report ingestion')

with st.sidebar:
    st.header('Data controls')
    st.caption('Live source: National Power Portal (CEA)')
    if st.button('Check for latest official reports', type='primary', use_container_width=True):
        with st.spinner('Checking CEA/NPP and downloading available Excel reports…'):
            try:
                from live_pipeline import run as live_run
                result=live_run()
                st.session_state['last_update']=result
                st.success(f"Checked {len(result['reports'])} report(s); {len(result['errors'])} error(s).")
            except Exception as e: st.error(str(e))
    st.caption('For unattended updates, schedule `python src/live_pipeline.py` daily. See docs/LIVE_SETUP.md.')

# Original audited annual dataset remains clearly separate from live raw extracts.
annual=ROOT/'data/processed/generation_clean.csv'
if not annual.exists(): run_annual()
df=pd.read_csv(annual)
fy=st.selectbox('Annual baseline',sorted(df.financial_year.unique(),reverse=True))
d=df[df.financial_year.eq(fy)].copy(); m=metrics(d)
a,b,c,e=st.columns(4)
a.metric('Annual actual generation',f"{m['actual_mu']:,.2f} MU")
b.metric('Annual programme',f"{m['program_mu']:,.2f} MU")
c.metric('Programme achievement',f"{m['achievement_pct']:.2f}%")
e.metric('Thermal share',f"{m['thermal_share_pct']:.2f}%")
left,right=st.columns(2)
with left: st.subheader('Actual vs programme'); st.plotly_chart(px.bar(d,x='category',y=['program_mu','actual_mu'],barmode='group'),use_container_width=True)
with right: st.subheader('Generation mix'); st.plotly_chart(px.pie(d,names='category',values='actual_mu',hole=.45),use_container_width=True)
st.subheader('Annual source data'); st.dataframe(d,use_container_width=True,hide_index=True)

st.divider(); st.header('Live CEA/NPP report archive')
latest=ROOT/'data/latest_update.json'
info=json.loads(latest.read_text()) if latest.exists() else st.session_state.get('last_update',{})
if info:
    st.caption(f"Last checked (UTC): {info.get('checked_at_utc','unknown')} • Source: {info.get('source_page','CEA/NPP')}")
    for rep in info.get('reports',[]):
        with st.expander(f"{rep['report']} — {rep['status']}"):
            st.write('Source:',rep['source_url']); st.write('Archived workbook:',rep['file']); st.write('SHA-256:',rep['sha256'])
            for sheet in rep.get('sheets',[]):
                st.write(f"Sheet: {sheet['sheet']} | {sheet['rows']} rows × {sheet['columns']} columns | {sheet['status']}")
                csv_path=ROOT/sheet['csv']
                if csv_path.exists():
                    raw=pd.read_csv(csv_path,header=None,dtype=str)
                    st.dataframe(raw.head(12),use_container_width=True,hide_index=True)
    if info.get('errors'): st.warning(f"Some reports could not be downloaded: {info['errors']}")
    st.info(info.get('note',''))
else:
    st.info('No live refresh has been run yet. Click “Check for latest official reports”. The annual baseline above is static and is not represented as live data.')

st.divider(); st.header('Ask the AI data analyst')
question=st.text_area('Ask about generation, plant performance, outages or data quality',placeholder='Which official outage reports were updated? What can this dataset tell us?')
if st.button('Ask AI',disabled=not question.strip()):
    context=build_context(d,info)
    with st.spinner('Analysing the available source data…'): st.write(answer(question,context))
st.caption('AI answers are grounded only in data currently loaded. Answers are worded by AI Horde (free, no key needed). No AI-generated values are added to the dataset.')
st.download_button('Download annual cleaned data',d.to_csv(index=False).encode(),'generation_clean.csv','text/csv')
