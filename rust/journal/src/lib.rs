//! AURIONS Event Journal — cognitive state persistence

use aurions_core::types::*;
use anyhow::Result;
use std::path::Path;

pub struct JournalStore {
    conn: rusqlite::Connection,
}

impl JournalStore {
    pub fn new<P: AsRef<Path>>(path: P) -> Result<Self> {
        let conn = rusqlite::Connection::open(path)?;
        conn.execute_batch(r#"
            CREATE TABLE IF NOT EXISTS journal_entries (
                id TEXT PRIMARY KEY,
                phase TEXT NOT NULL,
                process_mode TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );
        "#)?;
        Ok(Self { conn })
    }

    pub fn append(&self, entry: &JournalEntry) -> Result<()> {
        self.conn.execute(
            "INSERT INTO journal_entries (id, phase, process_mode, content, metadata, timestamp)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            rusqlite::params![
                entry.id.to_string(),
                format!("{:?}", entry.phase),
                format!("{:?}", entry.process_mode),
                entry.content,
                serde_json::to_string(&entry.metadata)?,
                entry.timestamp.to_rfc3339(),
            ],
        )?;
        Ok(())
    }

    pub fn replay(&self, from: std::time::SystemTime) -> Result<Vec<JournalEntry>> {
        let from_dt = chrono::DateTime::from(from);
        let from_str = from_dt.to_rfc3339();
        let mut stmt = self.conn.prepare(
            "SELECT id, phase, process_mode, content, metadata, timestamp FROM journal_entries
             WHERE timestamp >= ?1 ORDER BY timestamp ASC"
        )?;
        let rows = stmt.query_map(rusqlite::params![from_str], |row| {
            Ok(JournalEntry {
                id: uuid::Uuid::parse_str(&row.get::<_, String>(0)?)?,
                phase: match row.get::<_, String>(1)?.as_str() {
                    "Perception" => CognitivePhase::Perception,
                    "Representation" => CognitivePhase::Representation,
                    "WorkingMemory" => CognitivePhase::WorkingMemory,
                    "GlobalWorkspace" => CognitivePhase::GlobalWorkspace,
                    "Prediction" => CognitivePhase::Prediction,
                    "ReasoningDecision" => CognitivePhase::ReasoningDecision,
                    "Action" => CognitivePhase::Action,
                    "OutcomeEvaluation" => CognitivePhase::OutcomeEvaluation,
                    "Learning" => CognitivePhase::Learning,
                    _ => CognitivePhase::Perception,
                },
                process_mode: match row.get::<_, String>(2)?.as_str() {
                    "Fast" => ProcessMode::Fast,
                    "Slow" => ProcessMode::Slow,
                    _ => ProcessMode::Fast,
                },
                content: row.get(3)?,
                metadata: serde_json::from_str(&row.get::<_, String>(4)?)?,
                timestamp: chrono::DateTime::parse_from_rfc3339(&row.get::<_, String>(5)?)?.with_timezone(&chrono::Utc),
            })
        })?;
        rows.collect()
    }
}
