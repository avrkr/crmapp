import streamlit as st
import pymongo
from pymongo import MongoClient
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import time
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Advanced CRM System",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# MongoDB connection
@st.cache_resource
def init_connection():
    try:
        client = MongoClient(os.getenv('MONGODB_URI'))
        db = client[os.getenv('DATABASE_NAME')]
        return db
    except Exception as e:
        st.error(f"Failed to connect to MongoDB: {e}")
        return None

# Initialize database and collections
def init_database(db):
    # Create collections if they don't exist
    collections = ['customers', 'leads', 'opportunities', 'activities', 'users', 'email_templates']
    for collection in collections:
        if collection not in db.list_collection_names():
            db.create_collection(collection)
    
    # Create indexes
    db.customers.create_index([("email", pymongo.ASCENDING)], unique=True)
    db.leads.create_index([("email", pymongo.ASCENDING)], unique=True)
    db.opportunities.create_index([("name", pymongo.ASCENDING)])

# Email service
class EmailService:
    def __init__(self):
        self.smtp_server = os.getenv('GOOGLE_SMTP_SERVER')
        self.smtp_port = int(os.getenv('GOOGLE_SMTP_PORT'))
        self.email = os.getenv('GOOGLE_EMAIL')
        self.password = os.getenv('GOOGLE_APP_PASSWORD')
    
    def send_email(self, to_email, subject, body, is_html=False):
        try:
            msg = MIMEMultipart()
            msg['From'] = self.email
            msg['To'] = to_email
            msg['Subject'] = subject
            
            if is_html:
                msg.attach(MIMEText(body, 'html'))
            else:
                msg.attach(MIMEText(body, 'plain'))
            
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.email, self.password)
            text = msg.as_string()
            server.sendmail(self.email, to_email, text)
            server.quit()
            return True
        except Exception as e:
            st.error(f"Failed to send email: {e}")
            return False

# Authentication system
def authenticate_user(db, username, password):
    user = db.users.find_one({"username": username, "password": password})
    return user is not None

def setup_admin_user(db):
    if db.users.count_documents({}) == 0:
        db.users.insert_one({
            "username": "admin",
            "password": "admin123",
            "email": "admin@crm.com",
            "role": "admin",
            "created_at": datetime.now()
        })

# Session state management
def init_session_state():
    if 'authenticated' not in st.session_state:
        st.session_state.authenticated = False
    if 'current_user' not in st.session_state:
        st.session_state.current_user = None
    if 'current_page' not in st.session_state:
        st.session_state.current_page = "Dashboard"

# Login page
def login_page(db):
    st.title("CRM Login")
    
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("Login")
        
        if submit:
            if authenticate_user(db, username, password):
                st.session_state.authenticated = True
                st.session_state.current_user = username
                st.success("Login successful!")
                time.sleep(1)
                st.rerun()
            else:
                st.error("Invalid username or password")

# Dashboard
def dashboard_page(db):
    st.title("📊 CRM Dashboard")
    
    # Key metrics
    col1, col2, col3, col4 = st.columns(4)
    
    total_customers = db.customers.count_documents({})
    total_leads = db.leads.count_documents({})
    total_opportunities = db.opportunities.count_documents({})
    total_activities = db.activities.count_documents({})
    
    with col1:
        st.metric("Total Customers", total_customers)
    with col2:
        st.metric("Total Leads", total_leads)
    with col3:
        st.metric("Active Opportunities", total_opportunities)
    with col4:
        st.metric("Recent Activities", total_activities)
    
    # Recent activities
    st.subheader("Recent Activities")
    recent_activities = list(db.activities.find().sort("created_at", -1).limit(10))
    if recent_activities:
        activities_df = pd.DataFrame(recent_activities)
        st.dataframe(activities_df[['type', 'description', 'created_at']])
    else:
        st.info("No recent activities")
    
    # Opportunity pipeline
    st.subheader("Opportunity Pipeline")
    pipeline_data = list(db.opportunities.aggregate([
        {"$group": {"_id": "$stage", "count": {"$sum": 1}, "value": {"$sum": "$value"}}}
    ]))
    
    if pipeline_data:
        pipeline_df = pd.DataFrame(pipeline_data)
        fig = px.bar(pipeline_df, x='_id', y='value', title="Opportunity Value by Stage")
        st.plotly_chart(fig)

# Customer Management
def customers_page(db, email_service):
    st.title("👥 Customer Management")
    
    tab1, tab2, tab3 = st.tabs(["Add Customer", "View Customers", "Customer Analytics"])
    
    with tab1:
        st.subheader("Add New Customer")
        with st.form("add_customer"):
            col1, col2 = st.columns(2)
            
            with col1:
                name = st.text_input("Name*")
                email = st.text_input("Email*")
                phone = st.text_input("Phone")
                company = st.text_input("Company")
            
            with col2:
                industry = st.selectbox("Industry", ["Technology", "Healthcare", "Finance", "Retail", "Manufacturing", "Other"])
                status = st.selectbox("Status", ["Active", "Inactive", "Prospect"])
                customer_type = st.selectbox("Type", ["Enterprise", "SMB", "Individual"])
            
            notes = st.text_area("Notes")
            
            if st.form_submit_button("Add Customer"):
                if name and email:
                    customer_data = {
                        "name": name,
                        "email": email,
                        "phone": phone,
                        "company": company,
                        "industry": industry,
                        "status": status,
                        "type": customer_type,
                        "notes": notes,
                        "created_at": datetime.now(),
                        "updated_at": datetime.now()
                    }
                    
                    try:
                        db.customers.insert_one(customer_data)
                        # Log activity
                        db.activities.insert_one({
                            "type": "customer_added",
                            "description": f"Added customer: {name}",
                            "created_at": datetime.now(),
                            "user": st.session_state.current_user
                        })
                        st.success("Customer added successfully!")
                        
                        # Send welcome email
                        if st.checkbox("Send welcome email"):
                            subject = f"Welcome to Our Service, {name}!"
                            body = f"""
                            Dear {name},
                            
                            Thank you for choosing our services! We're excited to have you on board.
                            
                            Best regards,
                            CRM Team
                            """
                            if email_service.send_email(email, subject, body):
                                st.success("Welcome email sent!")
                        
                    except pymongo.errors.DuplicateKeyError:
                        st.error("A customer with this email already exists.")
                else:
                    st.error("Name and Email are required fields.")
    
    with tab2:
        st.subheader("Customer List")
        customers = list(db.customers.find().sort("created_at", -1))
        if customers:
            customers_df = pd.DataFrame(customers)
            st.dataframe(customers_df)
        else:
            st.info("No customers found")
    
    with tab3:
        st.subheader("Customer Analytics")
        if customers:
            # Industry distribution
            industry_data = list(db.customers.aggregate([
                {"$group": {"_id": "$industry", "count": {"$sum": 1}}}
            ]))
            if industry_data:
                industry_df = pd.DataFrame(industry_data)
                fig = px.pie(industry_df, values='count', names='_id', title="Customers by Industry")
                st.plotly_chart(fig)

# Lead Management
def leads_page(db, email_service):
    st.title("🎯 Lead Management")
    
    tab1, tab2, tab3 = st.tabs(["Add Lead", "View Leads", "Lead Conversion"])
    
    with tab1:
        st.subheader("Add New Lead")
        with st.form("add_lead"):
            col1, col2 = st.columns(2)
            
            with col1:
                name = st.text_input("Name*")
                email = st.text_input("Email*")
                phone = st.text_input("Phone")
                company = st.text_input("Company")
            
            with col2:
                source = st.selectbox("Source", ["Website", "Referral", "Social Media", "Cold Call", "Event", "Other"])
                status = st.selectbox("Status", ["New", "Contacted", "Qualified", "Disqualified"])
                priority = st.selectbox("Priority", ["Low", "Medium", "High"])
            
            notes = st.text_area("Notes")
            
            if st.form_submit_button("Add Lead"):
                if name and email:
                    lead_data = {
                        "name": name,
                        "email": email,
                        "phone": phone,
                        "company": company,
                        "source": source,
                        "status": status,
                        "priority": priority,
                        "notes": notes,
                        "created_at": datetime.now(),
                        "updated_at": datetime.now()
                    }
                    
                    try:
                        db.leads.insert_one(lead_data)
                        # Log activity
                        db.activities.insert_one({
                            "type": "lead_added",
                            "description": f"Added lead: {name}",
                            "created_at": datetime.now(),
                            "user": st.session_state.current_user
                        })
                        st.success("Lead added successfully!")
                    except pymongo.errors.DuplicateKeyError:
                        st.error("A lead with this email already exists.")
                else:
                    st.error("Name and Email are required fields.")
    
    with tab2:
        st.subheader("Lead List")
        leads = list(db.leads.find().sort("created_at", -1))
        if leads:
            leads_df = pd.DataFrame(leads)
            st.dataframe(leads_df)
        else:
            st.info("No leads found")
    
    with tab3:
        st.subheader("Convert Lead to Customer")
        leads = list(db.leads.find({"status": {"$in": ["New", "Contacted", "Qualified"]}}))
        if leads:
            lead_options = {f"{lead['name']} ({lead['email']})": lead for lead in leads}
            selected_lead_key = st.selectbox("Select Lead to Convert", list(lead_options.keys()))
            
            if st.button("Convert to Customer"):
                selected_lead = lead_options[selected_lead_key]
                
                # Create customer from lead
                customer_data = {
                    "name": selected_lead['name'],
                    "email": selected_lead['email'],
                    "phone": selected_lead.get('phone', ''),
                    "company": selected_lead.get('company', ''),
                    "industry": "Other",
                    "status": "Active",
                    "type": "Individual",
                    "notes": f"Converted from lead on {datetime.now().strftime('%Y-%m-%d')}",
                    "created_at": datetime.now(),
                    "updated_at": datetime.now()
                }
                
                try:
                    db.customers.insert_one(customer_data)
                    # Update lead status
                    db.leads.update_one(
                        {"_id": selected_lead['_id']},
                        {"$set": {"status": "Converted", "converted_at": datetime.now()}}
                    )
                    # Log activity
                    db.activities.insert_one({
                        "type": "lead_converted",
                        "description": f"Converted lead {selected_lead['name']} to customer",
                        "created_at": datetime.now(),
                        "user": st.session_state.current_user
                    })
                    st.success("Lead successfully converted to customer!")
                except pymongo.errors.DuplicateKeyError:
                    st.error("A customer with this email already exists.")
        else:
            st.info("No convertible leads found")

# Opportunity Management
def opportunities_page(db):
    st.title("💼 Opportunity Management")
    
    tab1, tab2, tab3 = st.tabs(["Add Opportunity", "View Opportunities", "Pipeline"])
    
    with tab1:
        st.subheader("Add New Opportunity")
        customers = list(db.customers.find({"status": "Active"}))
        customer_options = {f"{cust['name']} ({cust['company']})": cust for cust in customers}
        
        with st.form("add_opportunity"):
            name = st.text_input("Opportunity Name*")
            selected_customer_key = st.selectbox("Customer", list(customer_options.keys()))
            value = st.number_input("Value ($)", min_value=0.0, step=1000.0)
            stage = st.selectbox("Stage", ["Prospecting", "Qualification", "Proposal", "Negotiation", "Closed Won", "Closed Lost"])
            probability = st.slider("Probability (%)", 0, 100, 50)
            close_date = st.date_input("Expected Close Date")
            notes = st.text_area("Notes")
            
            if st.form_submit_button("Add Opportunity"):
                if name:
                    selected_customer = customer_options[selected_customer_key]
                    opportunity_data = {
                        "name": name,
                        "customer_id": selected_customer['_id'],
                        "customer_name": selected_customer['name'],
                        "value": value,
                        "stage": stage,
                        "probability": probability,
                        "close_date": close_date,
                        "notes": notes,
                        "created_at": datetime.now(),
                        "updated_at": datetime.now()
                    }
                    
                    db.opportunities.insert_one(opportunity_data)
                    # Log activity
                    db.activities.insert_one({
                        "type": "opportunity_added",
                        "description": f"Added opportunity: {name} (${value:,.2f})",
                        "created_at": datetime.now(),
                        "user": st.session_state.current_user
                    })
                    st.success("Opportunity added successfully!")
                else:
                    st.error("Opportunity name is required")
    
    with tab2:
        st.subheader("Opportunity List")
        opportunities = list(db.opportunities.find().sort("created_at", -1))
        if opportunities:
            opportunities_df = pd.DataFrame(opportunities)
            st.dataframe(opportunities_df)
        else:
            st.info("No opportunities found")
    
    with tab3:
        st.subheader("Sales Pipeline")
        pipeline_data = list(db.opportunities.aggregate([
            {"$group": {
                "_id": "$stage",
                "count": {"$sum": 1},
                "total_value": {"$sum": "$value"},
                "weighted_value": {"$sum": {"$multiply": ["$value", {"$divide": ["$probability", 100]}]}}
            }}
        ]))
        
        if pipeline_data:
            pipeline_df = pd.DataFrame(pipeline_data)
            
            col1, col2 = st.columns(2)
            
            with col1:
                fig1 = px.bar(pipeline_df, x='_id', y='total_value', 
                             title="Total Value by Stage")
                st.plotly_chart(fig1)
            
            with col2:
                fig2 = px.pie(pipeline_df, values='count', names='_id',
                             title="Opportunity Count by Stage")
                st.plotly_chart(fig2)

# Email Campaigns
def email_campaigns_page(db, email_service):
    st.title("📧 Email Campaigns")
    
    tab1, tab2, tab3 = st.tabs(["Send Email", "Templates", "Campaign History"])
    
    with tab1:
        st.subheader("Send Email")
        
        # Recipient selection
        recipient_type = st.radio("Send to:", ["Single Customer", "All Active Customers", "Segment"])
        
        if recipient_type == "Single Customer":
            customers = list(db.customers.find())
            customer_options = {f"{cust['name']} ({cust['email']})": cust for cust in customers}
            if customer_options:
                selected_customer_key = st.selectbox("Select Customer", list(customer_options.keys()))
                if selected_customer_key in customer_options:
                    recipients = [customer_options[selected_customer_key]['email']]
                else:
                    recipients = []
                    st.warning("No customer selected.")
            else:
                recipients = []
                st.warning("No customers found. Add customers to send emails to.")
        else:
            recipients = [cust['email'] for cust in db.customers.find({"status": "Active"})]
            st.info(f"Will send to {len(recipients)} active customers")
        
        # Email content
        subject = st.text_input("Subject")
        message_type = st.radio("Message Type", ["Plain Text", "HTML"])
        
        if message_type == "Plain Text":
            body = st.text_area("Message Body", height=200)
        else:
            body = st.text_area("HTML Body", height=200, 
                               value="<html><body><p>Your HTML content here</p></body></html>")
        
        if st.button("Send Email"):
            if subject and body and recipients:
                success_count = 0
                for recipient in recipients:
                    if email_service.send_email(recipient, subject, body, is_html=(message_type == "HTML")):
                        success_count += 1
                
                # Log activity
                db.activities.insert_one({
                    "type": "email_campaign",
                    "description": f"Sent email to {success_count} recipients: {subject}",
                    "created_at": datetime.now(),
                    "user": st.session_state.current_user
                })
                
                st.success(f"Successfully sent {success_count} out of {len(recipients)} emails")
            else:
                st.error("Please fill in all fields and select recipients")
    
    with tab2:
        st.subheader("Email Templates")
        
        # Save template
        with st.form("save_template"):
            template_name = st.text_input("Template Name")
            template_subject = st.text_input("Template Subject")
            template_body = st.text_area("Template Body", height=200)
            
            if st.form_submit_button("Save Template"):
                if template_name and template_subject and template_body:
                    template_data = {
                        "name": template_name,
                        "subject": template_subject,
                        "body": template_body,
                        "created_at": datetime.now(),
                        "created_by": st.session_state.current_user
                    }
                    db.email_templates.insert_one(template_data)
                    st.success("Template saved successfully!")
        
        # Load templates
        templates = list(db.email_templates.find())
        if templates:
            st.subheader("Saved Templates")
            for template in templates:
                with st.expander(template['name']):
                    st.write(f"Subject: {template['subject']}")
                    st.text_area("Body", template['body'], height=100, key=f"template_{template['_id']}")
                    if st.button("Use This Template", key=f"use_{template['_id']}"):
                        st.session_state.email_subject = template['subject']
                        st.session_state.email_body = template['body']
    
    with tab3:
        st.subheader("Campaign History")
        email_activities = list(db.activities.find({"type": "email_campaign"}).sort("created_at", -1).limit(20))
        if email_activities:
            for activity in email_activities:
                st.write(f"**{activity['created_at'].strftime('%Y-%m-%d %H:%M')}** - {activity['description']}")
        else:
            st.info("No email campaigns sent yet")

# Reports and Analytics
def reports_page(db):
    st.title("📈 Reports & Analytics")
    
    tab1, tab2, tab3 = st.tabs(["Sales Performance", "Customer Analytics", "Activity Reports"])
    
    with tab1:
        st.subheader("Sales Performance")
        
        # Monthly sales trend
        opportunities = list(db.opportunities.find({"stage": "Closed Won"}))
        if opportunities:
            sales_data = []
            for opp in opportunities:
                sales_data.append({
                    'month': opp['close_date'].strftime('%Y-%m') if isinstance(opp['close_date'], datetime) else opp['close_date'],
                    'value': opp['value']
                })
            
            sales_df = pd.DataFrame(sales_data)
            monthly_sales = sales_df.groupby('month')['value'].sum().reset_index()
            
            fig = px.line(monthly_sales, x='month', y='value', 
                         title="Monthly Sales Trend", markers=True)
            st.plotly_chart(fig)
    
    with tab2:
        st.subheader("Customer Analytics")
        
        # Customer growth
        customers = list(db.customers.find())
        if customers:
            growth_data = []
            for cust in customers:
                growth_data.append({
                    'month': cust['created_at'].strftime('%Y-%m'),
                    'count': 1
                })
            
            growth_df = pd.DataFrame(growth_data)
            monthly_growth = growth_df.groupby('month')['count'].sum().cumsum().reset_index()
            
            fig = px.line(monthly_growth, x='month', y='count', 
                         title="Customer Growth Over Time", markers=True)
            st.plotly_chart(fig)
    
    with tab3:
        st.subheader("Activity Reports")
        
        # User activity
        activities = list(db.activities.find())
        if activities:
            user_activity = []
            for activity in activities:
                user_activity.append({
                    'user': activity.get('user', 'Unknown'),
                    'type': activity['type']
                })
            
            activity_df = pd.DataFrame(user_activity)
            user_activity_count = activity_df.groupby('user')['type'].count().reset_index()
            
            fig = px.bar(user_activity_count, x='user', y='type', 
                        title="User Activity Count")
            st.plotly_chart(fig)

# Settings
def settings_page(db):
    st.title("⚙️ Settings")
    
    tab1, tab2 = st.tabs(["User Management", "System Settings"])
    
    with tab1:
        st.subheader("User Management")
        
        # Add new user
        with st.form("add_user"):
            st.write("Add New User")
            new_username = st.text_input("Username")
            new_password = st.text_input("Password", type="password")
            new_email = st.text_input("Email")
            new_role = st.selectbox("Role", ["user", "admin"])
            
            if st.form_submit_button("Add User"):
                if new_username and new_password:
                    user_data = {
                        "username": new_username,
                        "password": new_password,
                        "email": new_email,
                        "role": new_role,
                        "created_at": datetime.now()
                    }
                    
                    try:
                        db.users.insert_one(user_data)
                        st.success("User added successfully!")
                    except pymongo.errors.DuplicateKeyError:
                        st.error("Username already exists")
                else:
                    st.error("Username and password are required")
        
        # User list
        st.subheader("Existing Users")
        users = list(db.users.find())
        if users:
            users_df = pd.DataFrame(users)
            st.dataframe(users_df[['username', 'email', 'role', 'created_at']])
    
    with tab2:
        st.subheader("System Configuration")
        st.info("System settings can be configured here")
        
        # SMTP settings display
        st.write("Current SMTP Settings:")
        st.write(f"Server: {os.getenv('GOOGLE_SMTP_SERVER')}")
        st.write(f"Port: {os.getenv('GOOGLE_SMTP_PORT')}")
        st.write(f"Email: {os.getenv('GOOGLE_EMAIL')}")

# Main application
def main():
    init_session_state()
    
    # Initialize database connection
    db = init_connection()
    if db is None:
        st.error("Cannot connect to database. Please check your connection settings.")
        return
    
    # Setup admin user if not exists
    setup_admin_user(db)
    
    # Initialize email service
    email_service = EmailService()
    
    if not st.session_state.authenticated:
        login_page(db)
        return
    
    # Sidebar navigation
    with st.sidebar:
        st.title(f"Welcome, {st.session_state.current_user}!")
        st.divider()
        
        menu_options = {
            "Dashboard": "📊",
            "Customers": "👥",
            "Leads": "🎯",
            "Opportunities": "💼",
            "Email Campaigns": "📧",
            "Reports": "📈",
            "Settings": "⚙️"
        }
        
        selected = st.selectbox("Navigation", list(menu_options.keys()), 
                               format_func=lambda x: f"{menu_options[x]} {x}")
        
        st.divider()
        
        # Quick stats
        st.subheader("Quick Stats")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Customers", db.customers.count_documents({}))
            st.metric("Leads", db.leads.count_documents({}))
        with col2:
            st.metric("Opportunities", db.opportunities.count_documents({}))
            total_value = db.opportunities.aggregate([{"$group": {"_id": None, "total": {"$sum": "$value"}}}])
            total_value = list(total_value)
            if total_value:
                st.metric("Pipeline Value", f"${total_value[0]['total']:,.0f}")
        
        st.divider()
        
        if st.button("🚪 Logout"):
            st.session_state.authenticated = False
            st.session_state.current_user = None
            st.rerun()
    
    # Page routing
    if selected == "Dashboard":
        dashboard_page(db)
    elif selected == "Customers":
        customers_page(db, email_service)
    elif selected == "Leads":
        leads_page(db, email_service)
    elif selected == "Opportunities":
        opportunities_page(db)
    elif selected == "Email Campaigns":
        email_campaigns_page(db, email_service)
    elif selected == "Reports":
        reports_page(db)
    elif selected == "Settings":
        settings_page(db)

if __name__ == "__main__":
    main()