//! Cognitive state persistence — SQLite-backed

use crate::types::*;
use anyhow::Result;
use std::path::Path;

pub struct StateStore {
    conn: rusqlite::Connection,
}

impl StateStore {
    pub fn new<P: AsRef<Path>>(path: P) -> Result<Self> {
        let conn = rusqlite::Connection::open(path)?;
        conn.execute_batch(r#"
            CREATE TABLE IF NOT EXISTS cognitive_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS experience_log (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                modality TEXT NOT NULL,
                prediction_error REAL,
                confidence REAL,
                provenance TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                consolidation_score REAL,
                emotional_weight REAL
            );
            CREATE TABLE IF NOT EXISTS beliefs (
                id TEXT PRIMARY KEY,
                proposition TEXT NOT NULL,
                confidence REAL,
                support_evidence TEXT NOT NULL,
                contradict_evidence TEXT NOT NULL,
                provenance TEXT NOT NULL,
                stability REAL
            );
            CREATE TABLE IF NOT EXISTS skills (
                id TEXT PRIMARY KEY,
                pattern TEXT NOT NULL,
                usage_count INTEGER,
                success_rate REAL
            );
            CREATE TABLE IF NOT EXISTS predictions (
                id TEXT PRIMARY KEY,
                forecast TEXT NOT NULL,
                confidence REAL,
                horizon_seconds INTEGER,
                actual TEXT,
                error_magnitude REAL,
                evaluated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS goals (
                id TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                priority REAL,
                deadline TEXT,
                status TEXT NOT NULL
            );
        "#)?;
        Ok(Self { conn })
    }

    pub fn new_in_memory() -> Result<Self> {
        let conn = rusqlite::Connection::open_in_memory()?;
        Self::init_schema(&conn)?;
        Ok(Self { conn })
    }

    fn init_schema(conn: &rusqlite::Connection) -> Result<()> {
        conn.execute_batch(r#"
            CREATE TABLE IF NOT EXISTS cognitive_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS experience_log (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                modality TEXT NOT NULL,
                prediction_error REAL,
                confidence REAL,
                provenance TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                consolidation_score REAL,
                emotional_weight REAL
            );
            CREATE TABLE IF NOT EXISTS beliefs (
                id TEXT PRIMARY KEY,
                proposition TEXT NOT NULL,
                confidence REAL,
                support_evidence TEXT NOT NULL,
                contradict_evidence TEXT NOT NULL,
                provenance TEXT NOT NULL,
                stability REAL
            );
            CREATE TABLE IF NOT EXISTS skills (
                id TEXT PRIMARY KEY,
                pattern TEXT NOT NULL,
                usage_count INTEGER,
                success_rate REAL
            );
            CREATE TABLE IF NOT EXISTS predictions (
                id TEXT PRIMARY KEY,
                forecast TEXT NOT NULL,
                confidence REAL,
                horizon_seconds INTEGER,
                actual TEXT,
                error_magnitude REAL,
                evaluated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS goals (
                id TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                priority REAL,
                deadline TEXT,
                status TEXT NOT NULL
            );
        "#)?;
        Ok(())
    }

    pub fn save_state(&self, state: &CognitiveState) -> Result<()> {
        let json = serde_json::to_string(state)?;
        self.conn.execute(
            "INSERT OR REPLACE INTO cognitive_state (key, value, updated_at) VALUES (?1, ?2, ?3)",
            rusqlite::params!["current", json, chrono::Utc::now().to_rfc3339()],
        )?;
        Ok(())
    }

    pub fn load_state(&self) -> Result<Option<CognitiveState>> {
        let mut stmt = self.conn.prepare("SELECT value FROM cognitive_state WHERE key = ?1")?;
        let json: Option<String> = stmt.query_row(rusqlite::params!["current"], |row| row.get(0)).ok();
        json.map(|j| serde_json::from_str(&j)).transpose()
    }

    pub fn log_experience(&self, exp: &ExperienceEntry) -> Result<()> {
        self.conn.execute(
            r"INSERT INTO experience_log
               (id, content, modality, prediction_error, confidence, provenance, timestamp, consolidation_score, emotional_weight)
               VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)",
            rusqlite::params![
                exp.id.to_string(),
                exp.content,
                format!("{:?}", exp.modality),
                exp.prediction_error,
                exp.confidence.0,
                serde_json::to_string(&exp.provenance)?,
                exp.timestamp.to_rfc3339(),
                exp.consolidation_score,
                exp.emotional_weight,
            ],
        )?;
        Ok(())
    }

    pub fn get_recent_experiences(&self, limit: usize) -> Result<Vec<ExperienceEntry>> {
        let mut stmt = self.conn.prepare(
            "SELECT id, content, modality, prediction_error, confidence, provenance, timestamp, consolidation_score, emotional_weight
             FROM experience_log ORDER BY timestamp DESC LIMIT ?1"
        )?;
        let rows = stmt.query_map(rusqlite::params![limit], |row| {
            Ok(ExperienceEntry {
                id: Uuid::parse_str(&row.get::<_, String>(0)?)?,
                content: row.get(1)?,
                modality: match row.get::<_, String>(2)?.as_str() {
                    "Text" => Modality::Text,
                    "Voice" => Modality::Voice,
                    "Vision" => Modality::Vision,
                    "File" => Modality::File,
                    "Tool" => Modality::Tool,
                    _ => Modality::Internal,
                },
                prediction_error: row.get(3)?,
                confidence: Confidence::new(row.get(4)?),
                provenance: serde_json::from_str(&row.get::<_, String>(5)?)?,
                timestamp: chrono::DateTime::parse_from_rfc3339(&row.get::<_, String>(6)?)?.with_timezone(&chrono::Utc),
                consolidation_score: row.get(7)?,
                emotional_weight: row.get(8)?,
            })
        })?;
        rows.collect()
    }
}