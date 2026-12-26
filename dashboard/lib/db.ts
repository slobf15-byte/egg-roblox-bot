import { Pool } from "pg";
const g = globalThis as unknown as { eggslobPool?: Pool };
export const db = g.eggslobPool ?? new Pool({ connectionString: process.env.DATABASE_URL, ssl: { rejectUnauthorized: false }, max: 5, idleTimeoutMillis: 10000 });
if (process.env.NODE_ENV !== "production") g.eggslobPool = db;
