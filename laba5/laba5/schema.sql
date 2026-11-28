CREATE SCHEMA IF NOT EXISTS ddos_ai;
DO $$ BEGIN
 CREATE TYPE ddos_ai.attack_type AS ENUM ('UDP','SYN','HTTP');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
CREATE TABLE IF NOT EXISTS ddos_ai.experiments (
 id SERIAL PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
 model TEXT NOT NULL CHECK (length(trim(model)) > 0), attack ddos_ai.attack_type NOT NULL,
 features TEXT[] NOT NULL CHECK (cardinality(features)>0), active BOOLEAN NOT NULL,
 created DATE NOT NULL DEFAULT CURRENT_DATE
);
CREATE TABLE IF NOT EXISTS ddos_ai.runs (
 id SERIAL PRIMARY KEY, experiment_id INTEGER NOT NULL REFERENCES ddos_ai.experiments(id) ON DELETE RESTRICT ON UPDATE CASCADE,
 accuracy NUMERIC NOT NULL CHECK (accuracy BETWEEN 0 AND 1),
 f1_score NUMERIC NOT NULL CHECK (f1_score BETWEEN 0 AND 1),
 duration INTEGER NOT NULL CHECK (duration > 0), tested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
