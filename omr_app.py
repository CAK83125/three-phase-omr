import streamlit as st
import fitz  # PyMuPDF
import re
import random
import requests
import os

# --- CONFIGURATION ---
PDF_PATH = "question_bank.pdf"
NUM_QUESTIONS = 20

SCRIPT_URL = "https://script.google.com/macros/s/AKfycbxG-O5zm-4zMKXcdufI_mdPov0x8aeDYRC5lyDA66p-GfU_l67OMcvuA0z7f2D828hr/exec"

st.set_page_config(page_title="Three Phase Loco - OMR Test", layout="centered")

# --- PARSE PDF QUESTIONS & ANSWERS ---
@st.cache_data
def load_data_from_pdf(pdf_path):
    doc = fitz.open(pdf_path)
    full_text = ""
    answer_text = ""

    for page in doc:
        text = page.get_text("text")
        if "ANSWER KEY" in text or page.number >= len(doc) - 2:
            answer_text += "\n" + text
        else:
            full_text += "\n" + text

    answer_key = {}
    for match in re.finditer(r"(\d+)\s*:\s*([A-Da-d])", answer_text):
        q_num = match.group(1)
        ans = match.group(2).upper()
        answer_key[q_num] = ans

    questions = []
    q_blocks = re.split(r"(?=Q\.\s*\d+\.)", full_text)

    for block in q_blocks:
        block = block.strip()
        if not block.startswith("Q."):
            continue

        q_match = re.match(r"Q\.\s*(\d+)\.\s*(.*)", block, re.DOTALL)
        if not q_match:
            continue

        q_num = q_match.group(1)
        rest = q_match.group(2)

        parts = re.split(r"\n\s*(?=[A-Da-d][\)\.])", rest)
        if len(parts) >= 5:
            q_text = next(iter(parts)).strip().replace("\n", " ")
            options = [p.strip().replace("\n", " ") for p in parts[1:5]]

            if q_num in answer_key:
                questions.append({
                    "q_num": q_num,
                    "question": q_text,
                    "options": options,
                    "correct_letter": answer_key[q_num]
                })

    return questions

# --- LOAD QUESTIONS ---
if not os.path.exists(PDF_PATH):
    st.error(f"PDF file '{PDF_PATH}' not found!")
    st.stop()

all_questions = load_data_from_pdf(PDF_PATH)

# --- SESSION STATE ---
if "test_questions" not in st.session_state:
    st.session_state.test_questions = random.sample(
        all_questions, min(NUM_QUESTIONS, len(all_questions))
    )

# --- UI HEADER ---
st.title("🚆 Three Phase Loco - Online OMR Sheet")
st.write(
    f"Total Questions Loaded: **{len(all_questions)}** | "
    f"Randomly Selected: **{len(st.session_state.test_questions)}**"
)

# --- USER DETAILS & OMR FORM ---
with st.form("omr_form"):
    col1, col2 = st.columns(2)
    with col1:
        user_name = st.text_input("Candidate Name *")
    with col2:
        user_id = st.text_input("Employee / Roll ID *")

    st.divider()

    user_responses = {}

    for idx, item in enumerate(st.session_state.test_questions, start=1):
        st.markdown(f"**{idx}. [Q.{item['q_num']}]** {item['question']}")

        choice = st.radio(
            label=f"Select answer for Q.{item['q_num']}",
            options=item["options"],
            index=None,
            horizontal=False,
            key=f"q_{item['q_num']}",
            label_visibility="collapsed"
        )
        user_responses[item["q_num"]] = choice
        st.divider()

    submit_btn = st.form_submit_button("✅ Submit OMR Sheet", use_container_width=True)

# --- HANDLE SUBMISSION & SEND TO GOOGLE SHEET ---
if submit_btn:
    if not user_name.strip() or not user_id.strip():
        st.warning("⚠️ Please enter both your Name and Employee/Roll ID before submitting.")
    else:
        score = 0
        detailed_log = []

        for item in st.session_state.test_questions:
            q_num = item["q_num"]
            selected = user_responses[q_num]
            selected_letter = next(iter(selected)).upper() if selected else "UNANSWERED"
            selected_full = selected if selected else "UNANSWERED"
            correct_letter = item["correct_letter"]

            if selected_letter == correct_letter:
                score += 1

            detailed_log.append(f"Q{q_num}: [{selected_full}] (Key: {correct_letter})")

        payload = {
            "name": user_name.strip(),
            "id": user_id.strip(),
            "score": f"{score}/{len(st.session_state.test_questions)}",
            "responses": " | ".join(detailed_log)
        }

        res = requests.post(SCRIPT_URL, json=payload)

        if res.status_code == 200 and "OK" in res.text:
            st.success(
                f"🎉 OMR Submitted! Your Score: **{score} / {len(st.session_state.test_questions)}**"
            )
            st.info("Your responses have been recorded and sent to the administrator.")
        else:
            st.error("⚠️ Could not save responses. Please check the Apps Script deployment.")
