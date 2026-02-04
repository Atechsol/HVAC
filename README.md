# WorkNext Backend API

A production-ready FastAPI backend with MongoDB, featuring comprehensive user management, security, and rate limiting.

## Features

- 🚀 **FastAPI** - Modern, fast web framework for building APIs
- 🍃 **MongoDB** - NoSQL database with Motor async driver
- 🔒 **Security** - CORS, security headers, rate limiting
- 📝 **Validation** - Pydantic models for data validation
- 📊 **Health Checks** - Database connectivity monitoring
- 📖 **Auto Documentation** - Interactive API docs with Swagger UI

## Docker Setup

The application includes a complete Docker setup for both development and production environments.

### Development
```bash
cd docker
docker-compose up --build
```

### Production
```bash
cd docker
docker-compose -f docker-compose.prod.yml up --build -d
```

See `docker/README.md` for detailed Docker documentation.

## Project Structure

```
Backend/
├── main.py                 # FastAPI application & middleware setup
├── db/
│   └── mongo.py           # MongoDB connection configuration
├── models/
│   └── user.py            # Pydantic models for users
├── api/
│   └── v1/
│       ├── __init__.py
│       └── routes/
│           ├── __init__.py
│           └── users.py    # User CRUD operations
├── docker/                # Docker configuration files
│   ├── Dockerfile
│   ├── docker-compose.yml
│   ├── docker-compose.prod.yml
│   ├── nginx.conf
│   ├── init-mongo.js
│   ├── .dockerignore
│   └── README.md
├── pyproject.toml         # Project dependencies
└── README.md             # This file
```

## Installation

1. **Install dependencies:**
   ```bash
   uv sync
   ```

2. **Set up environment variables:**
   Create a `.env` file in the root directory:
   ```env
   MONGODB_URI=mongodb://localhost:27017/worknext
   ENVIRONMENT=development
   ```

3. **Start the development server:**
   ```bash
   uv run --active fastapi dev 
   ```

The API will be available at:
- **Server:** http://127.0.0.1:8000
- **API Docs:** http://127.0.0.1:8000/docs
- **Alternative Docs:** http://127.0.0.1:8000/redoc

## API Endpoints

### Health Checks

- `GET /` - General health check with database status
- `GET /health/db` - Detailed database health check

### User Management

All user endpoints are prefixed with `/users`:

#### Create User
```http
POST /users/
Content-Type: application/json

{
  "name": "John Doe",
  "email": "john@example.com",
  "age": 30,
  "is_active": true
}
```

#### Get Users
```http
GET /users/?skip=0&limit=10&active_only=true
```

#### Get User by ID
```http
GET /users/{user_id}
```

#### Update User
```http
PUT /users/{user_id}
Content-Type: application/json

{
  "name": "Jane Doe",
  "email": "jane@example.com"
}
```

#### Delete User
```http
DELETE /users/{user_id}?soft_delete=true
```

#### Get User by Email
```http
GET /users/search/email/{email}
```

#### Get User Statistics
```http
GET /users/stats/count
```

## Rate Limiting

- **General endpoints:** 10-30 requests per minute
- **Health checks:** 5-10 requests per minute
- Applied per IP address

## Security Features

- **CORS:** Configured for frontend development
- **Security Headers:** XSS protection, content type options, frame options
- **Rate Limiting:** Prevents abuse with configurable limits
- **Input Validation:** Pydantic models ensure data integrity

## Database Schema

### Users Collection

```javascript
{
  _id: ObjectId,
  name: String (required),
  email: String (required, unique),
  age: Number (optional),
  is_active: Boolean (default: true),
  created_at: Date,
  updated_at: Date
}
```

## Development

### Adding New Routes

1. Create a new router file in `api/v1/routes/`
2. Define your Pydantic models in `models/`
3. Include the router in `main.py`

### Environment Variables

- `MONGODB_URI` - MongoDB connection string
- `ENVIRONMENT` - Set to "production" for additional security

## Testing the API

Use the interactive documentation at `/docs` or test with curl:

```bash
# Create a user
curl -X POST "http://127.0.0.1:8000/users/" \
     -H "Content-Type: application/json" \
     -d '{"name":"Test User","email":"test@example.com","age":25}'

# Get all users
curl "http://127.0.0.1:8000/users/"

# Health check
curl "http://127.0.0.1:8000/"
```

## Production Deployment

For production deployment:

1. Set `ENVIRONMENT=production`
2. Configure proper CORS origins
3. Set up MongoDB authentication
4. Use a reverse proxy (nginx)
5. Enable HTTPS

## Contributing

1. Follow the existing project structure
2. Add proper type hints
3. Include rate limiting on new endpoints
4. Update this README for new features