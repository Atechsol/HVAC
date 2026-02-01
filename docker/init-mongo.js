// MongoDB initialization script
db = db.getSiblingDB('worknext');

// Create application user
db.createUser({
  user: 'appuser',
  pwd: 'apppass123',
  roles: [
    {
      role: 'readWrite',
      db: 'worknext'
    }
  ]
});

// Create collections with indexes
db.createCollection('users');

// Create indexes for users collection
db.users.createIndex({ "email": 1 }, { unique: true });
db.users.createIndex({ "createdAt": 1 });
db.users.createIndex({ "isActive": 1 });

// Insert sample data (optional)
db.users.insertOne({
  name: "Admin User",
  email: "admin@worknext.com",
  age: 30,
  isActive: true,
  createdAt: new Date(),
  updatedAt: new Date()
});

print("Database initialization completed.");