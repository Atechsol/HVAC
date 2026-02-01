# Docker Setup for WorkNext Backend

This directory contains all Docker-related files for running the WorkNext backend application in both development and production environments.

## Files Overview

- `Dockerfile` - Multi-stage build for the Python application
- `docker-compose.yml` - Development environment with hot reload
- `docker-compose.prod.yml` - Production environment with nginx
- `nginx.conf` - Nginx configuration for production
- `init-mongo.js` - MongoDB initialization script
- `docker-entrypoint.sh` - Application entrypoint script
- `.dockerignore` - Files to exclude from Docker build context
- `.env.example` - Environment variables template

## Quick Start

### Using the Management Script

A convenient management script is provided for common Docker operations:

```bash
# Make script executable (Linux/Mac)
chmod +x docker/manage.sh

# Development
./docker/manage.sh dev-up      # Start development environment
./docker/manage.sh dev-down    # Stop development environment
./docker/manage.sh dev-logs    # View logs
./docker/manage.sh dev-shell   # Open shell in container

# Production
./docker/manage.sh prod-up     # Start production environment
./docker/manage.sh prod-down   # Stop production environment
./docker/manage.sh prod-logs   # View logs

# Utilities
./docker/manage.sh build       # Build all images
./docker/manage.sh clean       # Clean up resources
```

### Manual Commands

## Development Setup

1. **Start the development environment:**
   ```bash
   cd docker
   docker-compose up --build
   ```

2. **Access the application:**
   - API: http://localhost:8000
   - API Docs: http://localhost:8000/docs
   - MongoDB Admin: http://localhost:8081 (admin/pass123)

3. **Stop the environment:**
   ```bash
   docker-compose down
   ```

## Production Setup

1. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with your production values
   ```

2. **Start the production environment:**
   ```bash
   cd docker
   docker-compose -f docker-compose.prod.yml up --build -d
   ```

3. **Access the application:**
   - API: http://localhost (nginx on port 80)
   - Health check: http://localhost/health

## Environment Variables

### Required
- `MONGODB_URI` - MongoDB connection string
- `ENVIRONMENT` - Set to "production" for production mode

### Optional
- `SECRET_KEY` - Application secret key
- `ALLOWED_ORIGINS` - CORS allowed origins (comma-separated)
- `RATE_LIMIT_REQUESTS` - Rate limit requests per window
- `RATE_LIMIT_WINDOW` - Rate limit window in seconds

## Docker Images

### Application Image
- **Base:** python:3.12-slim
- **Security:** Runs as non-root user
- **Health checks:** Built-in health monitoring
- **Dependencies:** Uses uv for fast Python package management

### Database
- **MongoDB 7.0** with authentication
- **Persistent storage** with named volumes
- **Initialization script** for database setup

### Production Stack
- **Nginx** as reverse proxy
- **SSL/TLS** ready (uncomment in nginx.conf)
- **Rate limiting** at nginx level
- **Security headers** configured

## Security Features

- Non-root container execution
- Minimal base images
- Security headers in nginx
- Rate limiting
- Environment-based configuration
- No sensitive data in images

## Monitoring

### Health Checks
- Application health: `GET /health`
- Database health: `GET /health/db`

### Logs
```bash
# View application logs
docker-compose logs app

# View nginx logs
docker-compose -f docker-compose.prod.yml logs nginx

# View database logs
docker-compose logs mongodb
```

## Scaling

For production scaling, consider:
- Using Docker Swarm or Kubernetes
- External MongoDB cluster
- Redis for session storage
- Load balancer for multiple app instances
- Monitoring with Prometheus/Grafana

## Troubleshooting

### Common Issues

1. **Port conflicts:** Change host ports in docker-compose files
2. **MongoDB connection:** Check MONGODB_URI environment variable
3. **Permission issues:** Ensure proper file permissions
4. **Memory issues:** Adjust Docker resource limits

### Debug Commands

```bash
# Enter application container
docker-compose exec app bash

# Check MongoDB connection
docker-compose exec mongodb mongo -u admin -p

# View container resource usage
docker stats
```

## Deployment Checklist

- [ ] Update environment variables
- [ ] Configure SSL certificates
- [ ] Set up proper domain
- [ ] Configure firewall rules
- [ ] Set up monitoring
- [ ] Configure backups
- [ ] Test all endpoints
- [ ] Verify security headers