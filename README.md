# BroncoBond

A friendship connection platform designed exclusively for Cal Poly Pomona students. Connect with fellow Broncos, make new friends, and build meaningful relationships in our vibrant campus community.

## Features

- **Student-Only Platform**: Verified CPP students only using @cpp.edu email verification
- **Smart Matching System**: Find friends based on shared interests, major, cultural background, and hobbies
- **Profile Creation**: Detailed profiles with bios, interests, fun prompts, and more
- **Messaging System**: Chat with your matches and plan meetups
- **Random Pairing**: Algorithm-based friend matching for diverse connections
- **Cultural Exchange**: Perfect for international students and transfer students

## Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd broncoBond
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   Create a `.env` file in the project root:
   ```env
   SECRET_KEY="dev-secret-key-change-in-production"
   MONGO_URI=""
   # Email Configuration (Gmail SMTP)
   MAIL_SERVER=smtp.gmail.com
   MAIL_PORT=587
   MAIL_USE_TLS=True
   MAIL_USERNAME=calpolybroncobond@gmail.com
   MAIL_PASSWORD=

# Session Security
SESSION_COOKIE_SECURE=False
   ```

5. **Set up MongoDB**
   - Install MongoDB on your system
   - Start MongoDB service
   - The app will automatically create the necessary collections

6. **Run the application**
   ```bash
   python app.py
   ```

7. **Access the application**
   Open your browser and go to `http://localhost:5001`

## Support
For support or questions, please contact the development team or create an issue in the repository.
