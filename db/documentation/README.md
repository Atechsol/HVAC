# MongoDB Documentation & Operations Guide

This document outlines the MongoDB architecture, configuration, and troubleshooting procedures for the WorkNext EOS project.

## 🏗 Architecture
The application uses **MongoDB 6.0** as the primary data store. 

### Replica Set Requirement
For production-grade features (specifically **Database Transactions**), MongoDB must be configured as a **Replica Set**. 
*   **Stand-alone mode**: Does NOT support transactions. `seed_users.py` and other transactional logic will fail.
*   **Replica Set mode**: Required. Even a single-node replica set is sufficient for functionality.

**To initialize a Replica Set on a new instance:**
```bash
docker exec -it <mongo_container_name> mongosh --eval "rs.initiate()"
```

## 🔐 Authentication & Security
The backend connects using a dedicated application user. By default, MongoDB does not have authentication enabled when first started without a volume, but once volumes are mapped and init scripts run, the following user is required:

*   **Database**: `worknext`
*   **User**: `appuser`
*   **Password**: `apppass123`
*   **Role**: `readWrite`

**Manually creating the user (if init-mongo.js fails):**
```bash
docker exec -it <mongo_container_name> mongosh worknext --eval "
db.createUser({
  user: 'appuser',
  pwd: 'apppass123',
  roles: [{ role: 'readWrite', db: 'worknext' }]
})"
```

## 🛠 Database Lifecycle
The connection is managed in `Backend/db/mongo.py`.
1.  **connect_to_mongo()**: Must be called at app startup or script entry. It initializes the `AsyncIOMotorClient`.
2.  **get_database()**: Returns the database instance defined in `settings.DATABASE_NAME`.
3.  **close_mongo_connection()**: Closes the connection pool. Must be called at app shutdown or script completion to avoid connection leaks.

## 🌱 Seeding Data
Initial admin users and system defaults are managed via `Backend/seed_users.py`.

### Proper Execution
To run the seed script in a production container:
```bash
docker exec -it -e ENVIRONMENT=dev <app_container_name> uv run python seed_users.py
```

### Safety Features
*   **Environment Block**: Prevents accidental seeding in production unless `ENVIRONMENT=dev` or a force flag is passed.
*   **Idempotency**: Checks if a user exists by email before attempting insertion.

## 🚨 Troubleshooting Common Issues

### 1. "Authentication failed" (Code 18)
*   **Cause**: The `appuser` doesn't exist in the `worknext` database.
*   **Fix**: Run the "Manually creating the user" command above.

### 2. "Transaction numbers are only allowed on a replica set member"
*   **Cause**: MongoDB is running in standalone mode.
*   **Fix**: Update `docker-compose.yml` with `--replSet rs0` and run `rs.initiate()`.

### 3. "401 Unauthorized" on Login
*   **Cause**: The database is connected, but the user being used for login does not exist in the `users` collection.
*   **Fix**: Run the Seeding Data command to re-populate the admin user.

---
*Last Updated: February 10, 2026*
