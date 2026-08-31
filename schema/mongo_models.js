/**
 * DataChat MongoDB Control Plane Schemas (Mongoose)
 * Location: schema/mongo_models.js
 */

const mongoose = require('mongoose');
const { Schema } = mongoose;

// 1. Organization Schema
const OrganizationSchema = new Schema({
  legalName: { type: String, required: true, trim: true },
  registrationType: { 
    type: String, 
    enum: ['udyam', 'gstin', 'cin', 'pan', 'other'], 
    required: true 
  },
  registrationNumber: { type: String, required: true, trim: true },
  // Unique SHA-256 hash of (registrationType + normalized registrationNumber)
  identityKey: { type: String, required: true, unique: true, index: true },
  verified: { type: Boolean, default: false },
  orgType: { type: String, default: 'msme' },
  websiteUrl: { type: String },
  theme: {
    primaryColor: { type: String, default: '#0969da' },
    accentColor: { type: String, default: '#002b49' },
    font: { type: String, default: 'Inter' },
    logoUrl: { type: String }
  },
  status: { 
    type: String, 
    enum: ['pending', 'trial', 'active', 'past_due', 'suspended', 'cancelled'], 
    default: 'trial',
    index: true 
  },
  plan: { 
    type: String, 
    enum: ['trial', 'starter', 'growth', 'enterprise'], 
    default: 'trial' 
  }
}, { timestamps: true });

// 2. User Schema
const UserSchema = new Schema({
  orgId: { type: Schema.Types.ObjectId, ref: 'Organization', required: true, index: true },
  fullName: { type: String, required: true },
  email: { type: String, required: true, lowercase: true, trim: true },
  passwordHash: { type: String, required: true, select: false },
  role: { type: String, enum: ['owner', 'admin', 'member'], default: 'member' },
  isActive: { type: Boolean, default: true }
}, { timestamps: true });

// Email unique per organization
UserSchema.index({ orgId: 1, email: 1 }, { unique: true });

// 3. Trial Schema
const TrialSchema = new Schema({
  orgId: { type: Schema.Types.ObjectId, ref: 'Organization', required: true, unique: true },
  identityKey: { type: String, required: true, unique: true, index: true },
  startedAt: { type: Date, default: Date.now },
  expiresAt: { type: Date, required: true },
  status: { 
    type: String, 
    enum: ['trialing', 'converted', 'expired', 'cancelled'], 
    default: 'trialing' 
  }
}, { timestamps: true });

// 4. Database Connection Schema
const DatabaseConnectionSchema = new Schema({
  orgId: { type: Schema.Types.ObjectId, ref: 'Organization', required: true, unique: true },
  dialect: { 
    type: String, 
    enum: ['mysql', 'postgresql', 'sqlite', 'sqlserver', 'bigquery'], 
    default: 'mysql' 
  },
  host: { type: String, required: true, default: 'localhost' },
  port: { type: Number, required: true, default: 3306 },
  databaseName: { type: String, required: true },
  username: { type: String, required: true },
  passwordCipher: { type: String, required: true, select: false }, // AES-256-GCM
  readOnlyVerified: { type: Boolean, default: false },
  sslEnabled: { type: Boolean, default: false },
  lastTestedAt: { type: Date },
  lastErrorMessage: { type: String }
}, { timestamps: true });

// 5. Versioned RAG Context Schema
const RagContextSchema = new Schema({
  orgId: { type: Schema.Types.ObjectId, ref: 'Organization', required: true, index: true },
  version: { type: Number, required: true, default: 1 },
  isActive: { type: Boolean, default: false, index: true },
  sourceType: { 
    type: String, 
    enum: ['ddl_paste', 'ddl_file', 'drawio_erd', 'live_introspection'], 
    required: true 
  },
  sourceHash: { type: String, required: true },
  schemaJson: { type: Schema.Types.Mixed, required: true },
  metricsJson: { type: Schema.Types.Mixed },
  ambiguityRulesJson: { type: Schema.Types.Mixed },
  ragMarkdown: { type: String, required: true },
  createdBy: { type: Schema.Types.ObjectId, ref: 'User' }
}, { timestamps: true });

RagContextSchema.index({ orgId: 1, version: 1 }, { unique: true });

module.exports = {
  Organization: mongoose.model('Organization', OrganizationSchema),
  User: mongoose.model('User', UserSchema),
  Trial: mongoose.model('Trial', TrialSchema),
  DatabaseConnection: mongoose.model('DatabaseConnection', DatabaseConnectionSchema),
  RagContext: mongoose.model('RagContext', RagContextSchema)
};
