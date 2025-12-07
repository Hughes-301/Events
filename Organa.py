import streamlit as st
from pathlib import Path
import os
import json
import pandas as pd
from datetime import datetime
import uuid
import smtplib
from email.message import EmailMessage
from io import BytesIO
import hashlib
import shutil

# ---------- CONFIG ----------
st.set_page_config(
    page_title="Youth Arise Events - Ashanti Region",
    layout="wide",
    page_icon="🍊"
)

# NOTE: Update this path to your actual logo location
DEFAULT_LOGO_PATH = r"C:\Users\USER\Desktop\Streamlit\logo-png.png" 
DATA_DIR = Path("data")
ADMINS_FILE = DATA_DIR / "admins.json"
EVENTS_DIR = DATA_DIR / "events"
EVENTS_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_ADMIN_RECIPIENT = "officeoftheorganisingdepartmen@gmail.com"

# ---------- CUSTOM CSS (ORANGE & WHITE THEME) ----------
def local_css():
    st.markdown("""
    <style>
        /* MAIN BACKGROUND */
        .stApp {
            background-color: #FFFFFF;
        }
        
        /* SIDEBAR STYLING */
        [data-testid="stSidebar"] {
            background-color: #FFF3E0; /* Light Orange */
            border-right: 1px solid #FFB74D;
        }
        
        /* HEADERS */
        h1, h2, h3 {
            color: #E65100; /* Dark Orange */
            font-family: 'Helvetica', sans-serif;
        }
        
        /* BUTTONS */
        .stButton > button {
            background-color: #FF6700; /* Vibrant Orange */
            color: white;
            border-radius: 8px;
            border: none;
            padding: 10px 20px;
            font-weight: bold;
            transition: all 0.3s ease;
        }
        .stButton > button:hover {
            background-color: #E64A19; /* Darker Orange on hover */
            color: white;
            box-shadow: 0 4px 8px rgba(0,0,0,0.2);
        }
        
        /* EVENT CARD STYLE */
        .event-card {
            background-color: white;
            border-left: 5px solid #FF6700;
            border-radius: 10px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
            transition: transform 0.2s;
        }
        .event-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 15px rgba(0,0,0,0.15);
        }
        
        /* INPUT FIELDS */
        .stTextInput > div > div > input {
            border-radius: 8px;
            border: 1px solid #FFCC80;
        }
        .stTextInput > div > div > input:focus {
            border-color: #FF6700;
            box-shadow: 0 0 5px rgba(255, 103, 0, 0.5);
        }
        
        /* FOOTER HIDING */
        footer {visibility: hidden;}
        
    </style>
    """, unsafe_allow_html=True)

local_css()

# ---------- SECRETS ----------
# ---------- SECRETS ----------
def load_secrets():
    out = {}
    # ------------------------------------------------------------------
    # ENTER YOUR GMAIL DETAILS DIRECTLY BELOW
    # ------------------------------------------------------------------
    out['smtp_server'] = "smtp.gmail.com"
    out['smtp_port'] = 587
    
    # 1. Your Gmail Address (The one sending the emails)
    out['smtp_user'] = "officeoftheorganisingdepartmen@gmail.com"
    
    # 2. Your Gmail App Password (The 16-character code)
    out['smtp_password'] = "bvxl cbur fkbw vchx" 
    
    # 3. Who receives the Excel reports? (The Admin)
    # We set this to the same email, but you can change it if you want the report sent elsewhere.
    out['admin_email'] = "officeoftheorganisingdepartmen@gmail.com" 
    
    return out

SECRETS = load_secrets()

# ---------- Utilities ----------
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def ensure_admin_store():
    if not ADMINS_FILE.exists():
        ADMINS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(ADMINS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)

def load_admins():
    ensure_admin_store()
    with open(ADMINS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_admins(admins):
    with open(ADMINS_FILE, "w", encoding="utf-8") as f:
        json.dump(admins, f, indent=2)

def register_admin(email, password):
    admins = load_admins()
    if any(a['email'].lower() == email.lower() for a in admins):
        return False, "An admin account with that email already exists."
    admins.append({
        "email": email,
        "password_hash": hash_password(password),
        "created_at": datetime.utcnow().isoformat()
    })
    save_admins(admins)
    return True, "Admin account created."

def verify_admin(email, password):
    admins = load_admins()
    ph = hash_password(password)
    for a in admins:
        if a['email'].lower() == email.lower() and a['password_hash'] == ph:
            return True
    return False

def save_event(event_meta, image_file=None):
    event_id = event_meta["id"]
    folder = EVENTS_DIR / event_id
    folder.mkdir(parents=True, exist_ok=True)
    if image_file:
        image_path = folder / "image.png"
        with open(image_path, "wb") as f:
            f.write(image_file.getvalue())
        event_meta["image_file_path"] = str(image_path)
    else:
        event_meta["image_file_path"] = None
    with open(folder / "meta.json", "w", encoding="utf-8") as f:
        json.dump(event_meta, f, ensure_ascii=False, indent=2)
    regfile = folder / "registrations.csv"
    if not regfile.exists():
        pd.DataFrame(columns=["reg_id", "name", "email", "phone", "timestamp", "extra"]).to_csv(regfile, index=False)

def delete_event(event_id):
    """
    Deletes the event folder and all its contents.
    """
    folder = EVENTS_DIR / event_id
    if folder.exists() and folder.is_dir():
        shutil.rmtree(folder)
        return True
    return False

def load_events():
    out = []
    if not EVENTS_DIR.exists():
        return out
    for p in sorted(EVENTS_DIR.iterdir(), key=lambda x: x.name):
        meta = p / "meta.json"
        if meta.exists():
            with open(meta, "r", encoding="utf-8") as f:
                try:
                    m = json.load(f)
                    if m.get("image_file_path") and os.path.exists(m["image_file_path"]):
                        m["image_preview"] = m["image_file_path"]
                    else:
                        m["image_preview"] = None
                    out.append(m)
                except json.JSONDecodeError:
                    continue
    def parse_dt(e):
        try:
            return datetime.fromisoformat(e.get("start_datetime"))
        except:
            return datetime.max
    out.sort(key=parse_dt)
    return out

def get_event_folder(eid):
    return EVENTS_DIR / eid

def add_registration(event_id, reg):
    folder = get_event_folder(event_id)
    regfile = folder / "registrations.csv"
    if regfile.exists():
        df = pd.read_csv(regfile)
    else:
        df = pd.DataFrame(columns=["reg_id", "name", "email", "phone", "timestamp", "extra"])
    new_row = pd.DataFrame([reg])
    df = pd.concat([df, new_row], ignore_index=True)
    df.to_csv(regfile, index=False)
    return df

# --- FIXED: Restored Missing Function ---
def get_registrations_df(event_id):
    folder = get_event_folder(event_id)
    regfile = folder / "registrations.csv"
    if regfile.exists():
        return pd.read_csv(regfile)
    else:
        return pd.DataFrame(columns=["reg_id", "name", "email", "phone", "timestamp", "extra"])

def df_to_excel_bytes(df):
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name="registrations")
    buffer.seek(0)
    return buffer.read()

def send_email(to_email, subject, html_body, attachments=None, inline_images=None):
    if not SECRETS.get("smtp_server"):
        return False, "SMTP not configured. Email not sent."
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = SECRETS["smtp_user"]
        msg["To"] = to_email
        msg.set_content("This is an HTML email.")
        msg.add_alternative(html_body, subtype='html')
        if inline_images:
            for cid, fname, content in inline_images:
                maintype = "image"
                subtype = fname.split(".")[-1]
                msg.get_payload()[1].add_related(content, maintype=maintype, subtype=subtype, cid=cid)
        if attachments:
            for fn, b in attachments:
                msg.add_attachment(b, maintype="application", subtype="octet-stream", filename=fn)
        server = smtplib.SMTP(SECRETS["smtp_server"], SECRETS["smtp_port"], timeout=60)
        server.starttls()
        server.login(SECRETS["smtp_user"], SECRETS["smtp_password"])
        server.send_message(msg)
        server.quit()
        return True, "Sent"
    except Exception as ex:
        return False, str(ex)

def try_load_local_logo():
    if os.path.exists(DEFAULT_LOGO_PATH):
        with open(DEFAULT_LOGO_PATH, "rb") as f:
            return f.read()
    return None

# ---------- Session defaults ----------
if "admin_email_logged" not in st.session_state:
    st.session_state["admin_email_logged"] = None
if "logo_bytes" not in st.session_state:
    st.session_state["logo_bytes"] = None
if "user_is_admin" not in st.session_state:
    st.session_state["user_is_admin"] = False

if st.session_state["logo_bytes"] is None:
    lb = try_load_local_logo()
    if lb:
        st.session_state["logo_bytes"] = lb

# ---------- UI helpers ----------
def app_header():
    # Styled header with orange accents
    cols = st.columns([1, 6, 1])
    if st.session_state.get("logo_bytes"):
        with cols[0]:
            st.image(st.session_state["logo_bytes"], width=100)
    
    with cols[1]:
        st.markdown("""
        <div style="text-align:center;">
          <h1 style="margin:0; font-size:36px; color:#E65100;">Youth Arise Organisation</h1>
          <h3 style="margin:0; font-size:18px; color:#FF9800;">Ashanti Region — Office of the Organising Department</h3>
        </div>
        """, unsafe_allow_html=True)
    
    st.markdown("""
    <div style="text-align:center; background-color:#FFF3E0; padding:15px; border-radius:10px; margin-top:20px; border:1px solid #FFCC80;">
        <p style="color:#555; margin-bottom:5px;"><strong>MISSION:</strong> Empowering youth, women, and children through capacity building and business incubation.</p>
        <p style="color:#555; margin:0;"><strong>VISION:</strong> Raising productive young leaders for community contribution.</p>
    </div>
    """, unsafe_allow_html=True)
    st.write("") # Spacer

def render_event_card(e, btn_text, btn_key_prefix):
    """ Helper to render a nice card for an event """
    # CSS class 'event-card' is defined in local_css()
    with st.container():
        st.markdown(f"""
        <div class="event-card">
            <h3 style="color:#FF6700; margin-top:0;">{e['title']}</h3>
        </div>
        """, unsafe_allow_html=True)
        
        c1, c2 = st.columns([1, 2])
        with c1:
            if e.get("image_preview"):
                # --- FIXED: use_column_width replaced with use_container_width ---
                st.image(e["image_preview"], use_container_width=True)
            else:
                st.markdown('<div style="height:150px; background:#eee; display:flex; align-items:center; justify-content:center; color:#999;">No Image</div>', unsafe_allow_html=True)
        with c2:
            st.markdown(f"🗓️ **Date:** {e.get('start_datetime', 'TBA')}")
            st.markdown(f"📍 **Venue:** {e.get('venue', 'TBA')}")
            st.markdown(f"💰 **Price:** {e.get('price', 'Free')}")
            st.markdown(f"📝 {e.get('description', '')}")
            
            if st.button(btn_text, key=f"{btn_key_prefix}_{e['id']}"):
                return True
    return False

app_header()

# ---------- Navigation ----------
nav = st.sidebar.radio("Navigation Menu", ["Home", "Attendee Portal", "Admin Portal", "Contact"])

# ------------------------ HOME ------------------------
if nav == "Home":
    st.markdown("## 🍊 Upcoming Events")
    st.write("Browse our latest events below. Click 'Register' to secure your spot.")
    
    events = load_events()
    if not events:
        st.info("No upcoming events found.")
    else:
        for e in events:
            clicked = render_event_card(e, "Register Now", "home_reg")
            if clicked:
                st.session_state["_to_register"] = e['id']
                st.query_params["register"] = e['id']
                st.rerun()

# ------------------ ATTENDEE PORTAL ------------------
elif nav == "Attendee Portal":
    st.markdown("## 🎟️ Attendee Registration")
    events = load_events()
    
    q_val = st.query_params.get("register")
    selected_event = next((ev for ev in events if ev['id'] == q_val), None) if q_val else None

    if not events:
        st.info("No events available at the moment.")
    elif not selected_event:
        st.write("Select an event to register:")
        for e in events:
            clicked = render_event_card(e, "Select Event", "portal_btn")
            if clicked:
                st.query_params["register"] = e['id']
                st.rerun()
    else:
        # Show Registration Form
        if st.button("← Back to all events"):
            st.query_params.clear()
            st.rerun()

        st.markdown(f"""
        <div style="background-color:#FFF3E0; padding:20px; border-radius:10px; border-left:5px solid #FF6700;">
            <h2 style="margin:0;">Registering for: {selected_event['title']}</h2>
            <p><strong>Venue:</strong> {selected_event.get('venue','TBA')} | <strong>Date:</strong> {selected_event.get('start_datetime')}</p>
        </div>
        """, unsafe_allow_html=True)
        
        st.write("")
        
        with st.form(f"form_reg_{selected_event['id']}"):
            c1, c2 = st.columns(2)
            with c1:
                name = st.text_input("Full Name")
                email = st.text_input("Email Address")
            with c2:
                phone = st.text_input("Phone Number")
                extra = st.text_area("Any Special Requests/Notes")
            
            submitted = st.form_submit_button("Complete Registration")
            
            if submitted:
                if not name or not email:
                    st.error("⚠️ Please provide at least your Name and Email.")
                else:
                    reg_id = str(uuid.uuid4())[:8]
                    reg = {
                        "reg_id": reg_id,
                        "name": name,
                        "email": email,
                        "phone": phone,
                        "timestamp": datetime.utcnow().isoformat(),
                        "extra": extra
                    }
                    df_after = add_registration(selected_event['id'], reg)
                    
                    # Success Message
                    st.balloons()
                    st.success(f"✅ Registration Successful! Your ID: {reg_id}")
                    
                    # --- 1. Prepare Email Content ---
                    inline_images = None
                    if st.session_state.get("logo_bytes"):
                        cid = "logo1"
                        inline_images = [(cid, "png", st.session_state["logo_bytes"])]
                        logo_html = f'<img src="cid:{cid}" alt="logo" style="width:140px;">'
                    else:
                        logo_html = "<h2 style='color:#FF6700;'>Youth Arise Organisation</h2>"

                    attendee_html = f"""
                    <html><body style="font-family: Arial, sans-serif; color:#333;">
                      <div style="border:2px solid #FF6700; border-radius:10px; padding:20px; max-width:500px; margin:auto;">
                        <div style="text-align:center; padding-bottom:10px; border-bottom:1px solid #eee;">{logo_html}</div>
                        <h2 style="text-align:center; color:#FF6700;">Ticket Receipt</h2>
                        <p>Hello <strong>{name}</strong>,</p>
                        <p>You are confirmed for <strong>{selected_event['title']}</strong>.</p>
                        
                        <div style="background-color:#FFF3E0; padding:15px; border-radius:5px; margin:15px 0;">
                             <p style="margin:5px 0;"><strong>🆔 Reg ID:</strong> {reg_id}</p>
                             <p style="margin:5px 0;"><strong>📅 Date:</strong> {selected_event.get('start_datetime','TBA')}</p>
                             <p style="margin:5px 0;"><strong>📍 Venue:</strong> {selected_event.get('venue','TBA')}</p>
                             <p style="margin:5px 0;"><strong>💰 Price:</strong> {selected_event.get('price','Free')}</p>
                        </div>
                        
                        <p style="text-align:center; font-size:12px; color:#666;">Please show this email at the entrance.</p>
                      </div>
                    </body></html>
                    """
                    
                    # --- 2. Send Email & Check for Errors ---
                    email_success, email_msg = send_email(email, f"Ticket: {selected_event['title']}", attendee_html, inline_images=inline_images)
                    
                    if email_success:
                        st.info(f"✅ A confirmation receipt has been sent to {email}.")
                    else:
                        st.warning("⚠️ Registration was saved, but the email could not be sent.")
                        st.error(f"Error details: {email_msg}")

                    # --- 3. Admin Threshold Logic ---
                    threshold = int(selected_event.get("admin_report_threshold", 0) or 0)
                    if threshold > 0 and len(df_after) % threshold == 0:
                        excel_bytes = df_to_excel_bytes(df_after)
                        admin_email = SECRETS.get("admin_email", DEFAULT_ADMIN_RECIPIENT)
                        send_email(admin_email,
                                   f"Report: {selected_event['title']}",
                                   f"<p>Event <strong>{selected_event['title']}</strong> has reached {len(df_after)} registrations.</p>",
                                   attachments=[(f"{selected_event['id']}_registrations.xlsx", excel_bytes)])

# ---------------- ADMIN PORTAL ----------------
elif nav == "Admin Portal":
    st.markdown("## 🔐 Admin Area")
    
    if not st.session_state["user_is_admin"]:
        # Login / Signup Tabs
        tab_login, tab_signup = st.tabs(["Login", "Create Admin Account"])
        
        with tab_login:
            with st.form("login_form"):
                st.subheader("Admin Login")
                li_email = st.text_input("Admin Email")
                li_pw = st.text_input("Password", type="password")
                if st.form_submit_button("Login"):
                    if verify_admin(li_email, li_pw):
                        st.session_state["user_is_admin"] = True
                        st.session_state["admin_email_logged"] = li_email
                        st.success("Login successful.")
                        st.rerun()
                    else:
                        st.error("Invalid email or password.")
                        
        with tab_signup:
            with st.form("signup_form"):
                st.subheader("New Admin Registration")
                su_email = st.text_input("Email")
                su_pw = st.text_input("Password", type="password")
                su_pw2 = st.text_input("Confirm Password", type="password")
                if st.form_submit_button("Create Account"):
                    if not su_email or not su_pw:
                        st.error("Fields cannot be empty.")
                    elif su_pw != su_pw2:
                        st.error("Passwords do not match.")
                    else:
                        ok, m = register_admin(su_email, su_pw)
                        if ok:
                            st.success(m)
                        else:
                            st.error(m)
    
    else:
        # LOGGED IN DASHBOARD
        st.success(f"Welcome back, {st.session_state.get('admin_email_logged')}")
        if st.button("Log Out"):
            st.session_state["user_is_admin"] = False
            st.session_state["admin_email_logged"] = None
            st.rerun()
            
        st.markdown("---")
        
        tabs = st.tabs(["➕ Create Event", "📋 My Events / Delete", "📊 Reports"])

        # ---------- TAB 1: CREATE ----------
        with tabs[0]:
            st.subheader("Create New Event")
            with st.form("create_ev"):
                c1, c2 = st.columns(2)
                with c1:
                    title = st.text_input("Event Title")
                    venue = st.text_input("Venue")
                    ticket_type = st.radio("Ticket Type", ["Free", "Paid"], horizontal=True)
                    price = st.text_input("Price (e.g., '50 GHS')") if ticket_type == "Paid" else "Free"
                with c2:
                    start_dt = st.text_input("Date & Time (YYYY-MM-DD HH:MM)")
                    capacity = st.number_input("Max Capacity (0 = Unlimited)", min_value=0, value=0)
                    admin_threshold = st.number_input("Email Report Threshold (0 = Off)", min_value=0, value=10)
                
                desc = st.text_area("Event Description")
                image_file = st.file_uploader("Event Banner Image", type=["png","jpg","jpeg"])
                
                if st.form_submit_button("🚀 Publish Event"):
                    if not title:
                        st.error("Title is required.")
                    else:
                        eid = "evt_" + str(uuid.uuid4())[:8]
                        start_iso = start_dt # Logic to parse if needed
                        meta = {
                            "id": eid,
                            "title": title,
                            "description": desc,
                            "start_datetime": start_iso,
                            "venue": venue,
                            "price": price,
                            "capacity": int(capacity),
                            "created_by": st.session_state.get("admin_email_logged"),
                            "created_at": datetime.utcnow().isoformat(),
                            "admin_report_threshold": int(admin_threshold)
                        }
                        save_event(meta, image_file=image_file)
                        st.success("Event created successfully!")
                        st.rerun()
        
        # ---------- TAB 2: MANAGE & DELETE ----------
        with tabs[1]:
            st.subheader("Manage Events")
            evs = load_events()
            if not evs:
                st.info("No events created yet.")
            else:
                for e in evs:
                    with st.expander(f"{e['title']} ({e.get('start_datetime', 'TBA')})"):
                        c1, c2 = st.columns([3, 1])
                        with c1:
                            st.write(f"**Venue:** {e.get('venue')}")
                            st.write(f"**Description:** {e.get('description')}")
                        with c2:
                            st.write("**Danger Zone**")
                            # Delete logic
                            confirm_del = st.checkbox("Confirm Delete", key=f"conf_{e['id']}")
                            if st.button("🗑️ Delete Event", key=f"del_{e['id']}", type="secondary"):
                                if confirm_del:
                                    success = delete_event(e['id'])
                                    if success:
                                        st.success("Event deleted.")
                                        st.rerun()
                                else:
                                    st.warning("Please check the confirmation box first.")

        # ---------- TAB 3: REPORTS ----------
        with tabs[2]:
            st.subheader("Download Registrations")
            evs = load_events()
            selected_report_evt = st.selectbox("Select Event", options=evs, format_func=lambda x: x['title'])
            if selected_report_evt:
                df = get_registrations_df(selected_report_evt['id'])
                st.write(f"Total Registrations: {len(df)}")
                st.dataframe(df)
                
                csv_data = df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    "Download CSV",
                    csv_data,
                    f"{selected_report_evt['title']}_regs.csv",
                    "text/csv"
                )

# ---------------- CONTACT ----------------
elif nav == "Contact":
    st.markdown("## 📞 Contact Us")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("""
        <div style="background-color:#FFF3E0; padding:20px; border-radius:10px;">
            <h3 style="color:#FF6700;">Get in Touch</h3>
            <p><strong>Email:</strong> officeoftheorganisingdepartmen@gmail.com</p>
            <p><strong>WhatsApp:</strong> 024 357 2925</p>
            <p><strong>Organiser:</strong> 055 130 1330</p>
        </div>
        """, unsafe_allow_html=True)
    with c2:
        st.markdown("""
        <div style="background-color:#FFF3E0; padding:20px; border-radius:10px;">
            <h3 style="color:#FF6700;">Location</h3>
            <p>KNUST Campus<br>Kumasi, Ashanti Region<br>Ghana</p>
        </div>
        """, unsafe_allow_html=True)
