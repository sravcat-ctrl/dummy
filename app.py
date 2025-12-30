import streamlit as st
import json
import time
import re
from openai import OpenAI
from pypdf import PdfReader
from docx import Document

# ==============================
# PAGE CONFIG
# ==============================
st.set_page_config(
    page_title="Rule Extractor Chatbot",
    page_icon="🤖",
    layout="centered"
)

st.title("🤖 Programming Rules Extractor Chatbot")
st.caption("Enter your OpenAI API key manually")

# ==============================
# SESSION STATE
# ==============================
if "messages" not in st.session_state:
    st.session_state.messages = []

if "api_key" not in st.session_state:
    st.session_state.api_key = ""

# ==============================
# MANUAL API KEY INPUT
# ==============================
if not st.session_state.api_key:
    st.session_state.api_key = st.text_input(
        "🔑 Enter your OpenAI API Key",
        type="password"
    )

if not st.session_state.api_key:
    st.stop()  # wait until API key entered

client = OpenAI(api_key=st.session_state.api_key)

# ==============================
# CHAT HISTORY
# ==============================
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ==============================
# FILE UPLOAD
# ==============================
uploaded_file = st.file_uploader(
    "📄 Upload guidelines (.txt, .pdf, .docx)",
    type=["txt", "pdf", "docx"]
)

if uploaded_file:
    st.session_state.messages.append({
        "role": "user",
        "content": f"Uploaded **{uploaded_file.name}**"
    })

# ==============================
# READ FILE
# ==============================
def read_file(file):
    if file.type == "application/pdf":
        reader = PdfReader(file)
        return " ".join(page.extract_text() or "" for page in reader.pages)
    if file.type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        doc = Document(file)
        return " ".join(p.text for p in doc.paragraphs)
    return file.read().decode("utf-8")

# ==============================
# CLEAN TEXT
# ==============================
def clean_text(text):
    text = re.sub(r'\n+', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'Page\s+\d+', '', text, flags=re.I)
    return text.strip()

# ==============================
# LARGE CHUNKING
# ==============================
def chunk_text(text, chunk_size=6000, overlap=500):
    chunks = []
    start = 0
    length = len(text)
    while start < length:
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks

# ==============================
# SAFE JSON PARSER
# ==============================
def safe_json_parse(text):
    match = re.search(r'\{[\s\S]*\}', text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return {"rules": []}

# ==============================
# RULE EXTRACTION
# ==============================
def extract_rules(chunk):
    prompt = f"""
Extract ALL programming rules from the text.
Group similar rules.
Be concise.
Return ONLY valid JSON.
No explanations or markdown.

Format:
{{
  "rules": [
    {{
      "rule": "Rule statement",
      "suggested_fix": "Suggested fix"
    }}
  ]
}}

TEXT:
{chunk}
"""
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0,
        messages=[{"role": "user", "content": prompt}]
    )
    return safe_json_parse(response.choices[0].message.content)

# ==============================
# PROCESS BUTTON
# ==============================
if uploaded_file and st.button("🚀 Extract Rules"):
    with st.chat_message("assistant"):
        st.markdown("📖 Reading and cleaning document...")
    text = clean_text(read_file(uploaded_file))
    chunks = chunk_text(text)

    with st.chat_message("assistant"):
        st.markdown(f"⚡ Processing **{len(chunks)} chunks**...")

    progress = st.progress(0)
    all_rules = []

    for i, chunk in enumerate(chunks):
        result = extract_rules(chunk)
        all_rules.extend(result.get("rules", []))
        progress.progress(int((i + 1) / len(chunks) * 100))

    # Deduplicate rules
    unique = []
    seen = set()
    for r in all_rules:
        key = r["rule"].lower()
        if key not in seen:
            seen.add(key)
            r["rule_id"] = f"R{len(unique)+1:03d}"
            unique.append(r)

    output = {"rules": unique}
    json_data = json.dumps(output, indent=2)

    st.session_state.messages.append({
        "role": "assistant",
        "content": f"✅ Done! Extracted **{len(unique)} rules**"
    })

    with st.chat_message("assistant"):
        st.json(output)

    st.download_button(
        "⬇️ Download JSON",
        data=json_data,
        file_name="extracted_rules.json",
        mime="application/json"
    )
