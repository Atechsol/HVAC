// MongoDB initialization script using environment variables
const dbName = process.env.MONGO_INITDB_DATABASE || 'worknext';
const appUser = process.env.MONGO_APP_USER || 'appuser';
const appPass = process.env.MONGO_APP_PASSWORD || 'apppass123';

db = db.getSiblingDB(dbName);

// Create application user
db.createUser({
  user: appUser,
  pwd: appPass,
  roles: [
    {
      role: 'readWrite',
      db: dbName
    }
  ]
});

// Create collections with indexes
db.createCollection('users');

// Create indexes for users collection
db.users.createIndex({ "email": 1 }, { unique: true });
db.users.createIndex({ "role": 1 });
db.users.createIndex({ "is_active": 1 });
db.users.createIndex({ "team_id": 1 });
db.users.createIndex({ "created_at": 1 });

print("Database initialization completed.");