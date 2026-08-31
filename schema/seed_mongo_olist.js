/**
 * DataChat MongoDB Seed Script for mongosh / mongo shell.
 * 
 * Usage:
 *   mongosh datachat_control_plane schema/seed_mongo_olist.js
 * Or inside mongosh:
 *   use datachat_control_plane
 *   load("schema/seed_mongo_olist.js")
 */

const orgId = ObjectId("66d3a1f81e3a4c001f9a0001");

// 1. Insert/Update Organization
db.organizations.updateOne(
  { _id: orgId },
  {
    $set: {
      legalName: "Olist Servicos de Tecnologia S.A.",
      registrationType: "udyam",
      registrationNumber: "UDYAM-KA-03-0099887",
      identityKey: "c6587c6981cf0506bb803b9b47e2213768fb714d6428c03e30fbb8d6411516e8",
      verified: true,
      orgType: "msme",
      websiteUrl: "https://olist.com",
      theme: {
        primaryColor: "#ff6b00",
        accentColor: "#002b49",
        font: "Inter",
        logoUrl: "https://olist.com/logo.png"
      },
      status: "active",
      plan: "growth",
      updatedAt: new Date()
    },
    $setOnInsert: {
      createdAt: new Date()
    }
  },
  { upsert: true }
);

// 2. Insert/Update Admin User
db.users.updateOne(
  { email: "admin@olist.com", orgId: orgId },
  {
    $set: {
      fullName: "Olist Admin",
      passwordHash: "$2a$10$wTK/p6M8L9Gz9V0x9mE9EuN8oP7Q6R5S4T3U2V1W0X9Y8Z7A6B5C",
      role: "owner",
      isActive: true,
      updatedAt: new Date()
    },
    $setOnInsert: {
      createdAt: new Date()
    }
  },
  { upsert: true }
);

// 3. Insert/Update Trial
db.trials.updateOne(
  { orgId: orgId },
  {
    $set: {
      identityKey: "c6587c6981cf0506bb803b9b47e2213768fb714d6428c03e30fbb8d6411516e8",
      startedAt: new Date(),
      expiresAt: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000),
      status: "trialing"
    }
  },
  { upsert: true }
);

// 4. Insert/Update Database Connection
db.database_connections.updateOne(
  { orgId: orgId },
  {
    $set: {
      dialect: "mysql",                      // Change to 'postgresql' if using Postgres
      host: "localhost",                     // Your DB Host
      port: 3306,                            // Your DB Port
      databaseName: "olist",                 // Your DB Name
      username: "YOUR_READONLY_USERNAME",    // <<< REPLACE WITH YOUR READ-ONLY USERNAME
      passwordCipher: "YOUR_READONLY_PASSWORD", // <<< REPLACE WITH YOUR READ-ONLY PASSWORD
      readOnlyVerified: true,
      sslEnabled: false,
      lastTestedAt: new Date()
    }
  },
  { upsert: true }
);

print("✅ Olist dummy organization and read-only connection seeded successfully in MongoDB!");
