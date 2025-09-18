# CPP Connect

A friendship connection platform designed exclusively for Cal Poly Pomona students. Connect with fellow Broncos, make new friends, and build meaningful relationships in our vibrant campus community.

## Features

- **Student-Only Platform**: Verified CPP students only using @cpp.edu email verification
- **Smart Matching System**: Find friends based on shared interests, major, cultural background, and hobbies
- **Profile Creation**: Detailed profiles with bios, interests, fun prompts, and more
- **Messaging System**: Chat with your matches and plan meetups
- **Random Pairing**: Algorithm-based friend matching for diverse connections
- **Cultural Exchange**: Perfect for international students and transfer students

## Technology Stack

- **Backend**: Python Flask
- **Frontend**: HTML5, CSS3, JavaScript (ES6+)
- **Database**: MongoDB
- **Email**: Flask-Mail for verification
- **Styling**: Bootstrap 5 + Custom CSS

## Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd cpp-connect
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
   SECRET_KEY=your-secret-key-here
   MONGODB_URI=mongodb://localhost:27017/cpp_connect
   MAIL_USERNAME=your-email@gmail.com
   MAIL_PASSWORD=your-app-password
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
   Open your browser and go to `http://localhost:5000`

## Configuration

### MongoDB Setup
The application uses MongoDB for data storage. Make sure MongoDB is running and update the `MONGODB_URI` in your `.env` file.

### Email Configuration
For email verification to work, you need to configure SMTP settings:

1. **Gmail Setup** (recommended):
   - Enable 2-factor authentication
   - Generate an App Password
   - Use your Gmail address and App Password in the `.env` file

2. **Other SMTP providers**:
   - Update the SMTP settings in `config.py`
   - Modify `MAIL_SERVER`, `MAIL_PORT`, etc.

## Database Schema

### Collections

1. **users**: User accounts and authentication
   ```json
   {
     "_id": ObjectId,
     "email": "user@cpp.edu",
     "username": "username",
     "password": "hashed_password",
     "verified": boolean,
     "verification_token": "token",
     "created_at": datetime
   }
   ```

2. **profiles**: User profile information
   ```json
   {
     "_id": ObjectId,
     "user_id": ObjectId,
     "bio": "user bio",
     "major": "Computer Science",
     "interests": ["Technology", "Gaming"],
     "hobbies": ["Reading", "Hiking"],
     "cultural_background": "Asian-American",
     "year": "Junior",
     "fun_prompts": {
       "prompt1": "response1",
       "prompt2": "response2",
       "prompt3": "response3"
     },
     "updated_at": datetime
   }
   ```

3. **matches**: User matches/connections
   ```json
   {
     "_id": ObjectId,
     "user1": ObjectId,
     "user2": ObjectId,
     "created_at": datetime,
     "status": "active"
   }
   ```

4. **messages**: Chat messages
   ```json
   {
     "_id": ObjectId,
     "match_id": ObjectId,
     "sender_id": ObjectId,
     "message": "message text",
     "timestamp": datetime
   }
   ```

## API Endpoints

- `GET /` - Home page
- `GET /login` - Login page
- `POST /login` - User login
- `GET /signup` - Registration page
- `POST /signup` - User registration
- `GET /verify/<token>` - Email verification
- `GET /dashboard` - User dashboard
- `GET /profile` - Profile page
- `POST /profile` - Update profile
- `GET /find_matches` - Find potential matches
- `GET /match/<user_id>` - Create a match
- `GET /my_matches` - View current matches
- `GET /chat/<match_id>` - Chat interface
- `POST /send_message` - Send a message
- `GET /logout` - User logout

## Features in Detail

### User Authentication
- CPP email verification required
- Secure password hashing with Werkzeug
- Session-based authentication
- Email verification system

### Profile System
- Comprehensive profile creation
- Interest and hobby selection
- Fun prompt responses
- Cultural background information
- Academic information (major, year)

### Matching System
- Filter-based matching (major, interests, cultural background)
- Random pairing algorithm
- Profile compatibility scoring
- Match creation and management

### Messaging System
- Real-time chat interface
- Message history
- User profile sidebar in chat
- Responsive design

## Security Features

- Password hashing with Werkzeug
- CSRF protection
- Input validation and sanitization
- Email verification for account activation
- CPP domain validation

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For support or questions, please contact the development team or create an issue in the repository.

## Future Enhancements

- Real-time notifications
- Mobile app development
- Advanced matching algorithms
- Group matching features
- Event planning integration
- Study group formation
- Campus event integration

---

Made with ❤️ for Cal Poly Pomona students
