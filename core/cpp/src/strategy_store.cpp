#include "aurions/strategy_store.hpp"

#include <sqlite3.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iterator>
#include <random>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace aurions {
namespace {

using IdBytes = std::array<unsigned char, 16>;

std::int64_t now_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

IdBytes make_id() {
    std::random_device random;
    IdBytes bytes{};
    for (auto& byte : bytes) byte = static_cast<unsigned char>(random() & 0xffU);
    bytes[6] = static_cast<unsigned char>((bytes[6] & 0x0fU) | 0x40U);
    bytes[8] = static_cast<unsigned char>((bytes[8] & 0x3fU) | 0x80U);
    return bytes;
}

std::string format_id(const IdBytes& bytes) {
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    result.reserve(36);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) result.push_back('-');
        result.push_back(hex[bytes[i] >> 4U]);
        result.push_back(hex[bytes[i] & 0x0fU]);
    }
    return result;
}

IdBytes parse_id(std::string_view value, const char* label) {
    if (value.size() != 36) throw std::invalid_argument(std::string(label) + " must be a UUID");
    IdBytes bytes{};
    auto nibble = [](char c) -> unsigned char {
        if (c >= '0' && c <= '9') return static_cast<unsigned char>(c - '0');
        if (c >= 'a' && c <= 'f') return static_cast<unsigned char>(c - 'a' + 10);
        if (c >= 'A' && c <= 'F') return static_cast<unsigned char>(c - 'A' + 10);
        throw std::invalid_argument("UUID contains a non-hexadecimal character");
    };
    std::size_t out = 0;
    for (std::size_t i = 0; i < value.size();) {
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (value[i++] != '-') throw std::invalid_argument("UUID is malformed");
            continue;
        }
        if (out >= bytes.size() || i + 1 >= value.size())
            throw std::invalid_argument("UUID is malformed");
        bytes[out++] = static_cast<unsigned char>(
            (nibble(value[i]) << 4U) | nibble(value[i + 1]));
        i += 2;
    }
    if (out != bytes.size()) throw std::invalid_argument("UUID is malformed");
    return bytes;
}

void check(int rc, sqlite3* db, std::string_view operation) {
    if (rc != SQLITE_OK && rc != SQLITE_ROW && rc != SQLITE_DONE)
        throw std::runtime_error(std::string(operation) + ": " + sqlite3_errmsg(db));
}

void exec(sqlite3* db, const char* sql) {
    char* error = nullptr;
    const int rc = sqlite3_exec(db, sql, nullptr, nullptr, &error);
    if (rc != SQLITE_OK) {
        const std::string message = error ? error : sqlite3_errmsg(db);
        sqlite3_free(error);
        throw std::runtime_error("SQLite execution failed: " + message);
    }
}

class Statement final {
public:
    Statement(sqlite3* db, const char* sql) : db_(db) {
        check(sqlite3_prepare_v2(db, sql, -1, &stmt_, nullptr), db, "prepare statement");
    }
    ~Statement() { sqlite3_finalize(stmt_); }
    Statement(const Statement&) = delete;
    Statement& operator=(const Statement&) = delete;
    sqlite3_stmt* get() const noexcept { return stmt_; }
private:
    sqlite3* db_{};
    sqlite3_stmt* stmt_{};
};

class Transaction final {
public:
    explicit Transaction(sqlite3* db) : db_(db) { exec(db_, "BEGIN IMMEDIATE"); }
    ~Transaction() {
        if (!committed_) sqlite3_exec(db_, "ROLLBACK", nullptr, nullptr, nullptr);
    }
    void commit() {
        exec(db_, "COMMIT");
        committed_ = true;
    }
private:
    sqlite3* db_{};
    bool committed_{};
};

void bind_id(sqlite3* db, sqlite3_stmt* stmt, int index, const IdBytes& id) {
    check(sqlite3_bind_blob(stmt, index, id.data(), static_cast<int>(id.size()),
                            SQLITE_TRANSIENT), db, "bind UUID");
}

void bind_text(sqlite3* db, sqlite3_stmt* stmt, int index, const std::string& value) {
    check(sqlite3_bind_text(stmt, index, value.data(), static_cast<int>(value.size()),
                            SQLITE_TRANSIENT), db, "bind text");
}

std::string column_text(sqlite3_stmt* stmt, int column) {
    const auto* value = sqlite3_column_text(stmt, column);
    const int size = sqlite3_column_bytes(stmt, column);
    return value ? std::string(reinterpret_cast<const char*>(value),
                               static_cast<std::size_t>(size)) : std::string{};
}

std::string json_escape(std::string_view value) {
    std::string output;
    output.reserve(value.size() + 8);
    for (const unsigned char c : value) {
        switch (c) {
            case '"': output += "\\\""; break;
            case '\\': output += "\\\\"; break;
            case '\b': output += "\\b"; break;
            case '\f': output += "\\f"; break;
            case '\n': output += "\\n"; break;
            case '\r': output += "\\r"; break;
            case '\t': output += "\\t"; break;
            default:
                if (c < 0x20) {
                    constexpr char hex[] = "0123456789abcdef";
                    output += "\\u00";
                    output.push_back(hex[(c >> 4U) & 0x0fU]);
                    output.push_back(hex[c & 0x0fU]);
                } else {
                    output.push_back(static_cast<char>(c));
                }
        }
    }
    return output;
}

struct StrategyStats {
    std::string strategy_ref;
    std::int64_t successes{};
    std::int64_t trials{};
    std::int64_t local_successes{};
    std::int64_t local_trials{};
    std::int64_t transferred_successes{};
    std::int64_t transferred_trials{};
    double posterior{};
    double score{};
};

StrategyStats read_stats(sqlite3* db, const std::string& context,
                         const std::string& strategy) {
    StrategyStats stats;
    stats.strategy_ref = strategy;
    {
        Statement query(db, R"sql(
            SELECT
              coalesce(sum(CASE WHEN json_extract(e.details_json,'$.outcome')='success'
                                THEN 1 ELSE 0 END),0),
              count(*)
            FROM predictions p
            JOIN prediction_evaluations e ON e.prediction_id=p.prediction_id
            WHERE p.subject_ref='strategy-selection'
              AND p.status='evaluated'
              AND e.evaluator='caller_classified'
              AND json_extract(p.expected_outcome_json,'$.context_ref')=?1
              AND json_extract(p.expected_outcome_json,'$.strategy_ref')=?2
              AND ((json_extract(e.details_json,'$.outcome')='success' AND e.result='correct')
                OR (json_extract(e.details_json,'$.outcome')='failure' AND e.result='incorrect'))
              AND json_extract(e.details_json,'$.sensitivity')=0
              AND json_extract(e.details_json,'$.source_type')
                    IN ('strategy_feedback','strategy_evaluation')
              AND json_extract(e.details_json,'$.provenance_ref') =
                    'prediction:' || lower(
                      substr(hex(p.prediction_id),1,8)||'-'||
                      substr(hex(p.prediction_id),9,4)||'-'||
                      substr(hex(p.prediction_id),13,4)||'-'||
                      substr(hex(p.prediction_id),17,4)||'-'||
                      substr(hex(p.prediction_id),21,12))
        )sql");
        bind_text(db, query.get(), 1, context);
        bind_text(db, query.get(), 2, strategy);
        const int rc = sqlite3_step(query.get());
        check(rc, db, "read local strategy outcome history");
        stats.local_successes = sqlite3_column_int64(query.get(), 0);
        stats.local_trials = sqlite3_column_int64(query.get(), 1);
    }

    // Public aggregate outcomes may inform a different public route, but no
    // private context or content crosses this boundary. The exact context is
    // excluded so local evidence is never double-counted.
    if (context.rfind("cognition-chat-v1:public:", 0) == 0) {
        Statement query(db, R"sql(
            SELECT
              coalesce(sum(CASE WHEN json_extract(e.details_json,'$.outcome')='success'
                                THEN 1 ELSE 0 END),0),
              count(*)
            FROM predictions p
            JOIN prediction_evaluations e ON e.prediction_id=p.prediction_id
            WHERE p.subject_ref='strategy-selection'
              AND p.status='evaluated'
              AND e.evaluator='caller_classified'
              AND json_extract(p.expected_outcome_json,'$.context_ref')
                    LIKE 'cognition-chat-v1:public:%'
              AND json_extract(p.expected_outcome_json,'$.context_ref')<>?1
              AND json_extract(p.expected_outcome_json,'$.strategy_ref')=?2
              AND ((json_extract(e.details_json,'$.outcome')='success' AND e.result='correct')
                OR (json_extract(e.details_json,'$.outcome')='failure' AND e.result='incorrect'))
              AND json_extract(e.details_json,'$.sensitivity')=0
              AND json_extract(e.details_json,'$.source_type')
                    IN ('strategy_feedback','strategy_evaluation')
              AND json_extract(e.details_json,'$.provenance_ref') =
                    'prediction:' || lower(
                      substr(hex(p.prediction_id),1,8)||'-'||
                      substr(hex(p.prediction_id),9,4)||'-'||
                      substr(hex(p.prediction_id),13,4)||'-'||
                      substr(hex(p.prediction_id),17,4)||'-'||
                      substr(hex(p.prediction_id),21,12))
        )sql");
        bind_text(db, query.get(), 1, context);
        bind_text(db, query.get(), 2, strategy);
        const int rc = sqlite3_step(query.get());
        check(rc, db, "read transferred public strategy outcome history");
        stats.transferred_successes = sqlite3_column_int64(query.get(), 0);
        stats.transferred_trials = sqlite3_column_int64(query.get(), 1);
    }

    stats.successes = stats.local_successes + stats.transferred_successes;
    stats.trials = stats.local_trials + stats.transferred_trials;
    // Beta(1,1) posterior mean: public transfer is empirical evidence, not a
    // fixed strategy preference. Local and transferred counts stay explicit.
    stats.posterior = static_cast<double>(stats.successes + 1) /
                      static_cast<double>(stats.trials + 2);
    return stats;
}

void validate_ref(const std::string& value, const char* label) {
    if (value.empty() || value.size() > 512)
        throw std::invalid_argument(std::string(label) + " must contain 1-512 bytes");
}

}  // namespace

StrategyStore::StrategyStore(const std::filesystem::path& database_path) {
    const auto parent = database_path.parent_path();
    if (!parent.empty()) std::filesystem::create_directories(parent);
    const int rc = sqlite3_open_v2(database_path.string().c_str(), &db_,
        SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_FULLMUTEX, nullptr);
    if (rc != SQLITE_OK) {
        const std::string message = db_ ? sqlite3_errmsg(db_) : "unable to allocate SQLite handle";
        if (db_) sqlite3_close(db_);
        db_ = nullptr;
        throw std::runtime_error("cannot open strategy database: " + message);
    }
    try {
        exec(db_, "PRAGMA foreign_keys=ON");
        check(sqlite3_busy_timeout(db_, 5000), db_, "configure SQLite busy timeout");
        // These definitions match the canonical aurion_memory.base.sql tables.
        // An incompatible existing schema fails closed rather than creating a
        // parallel strategy-history store.
        exec(db_, R"sql(
            CREATE TABLE IF NOT EXISTS predictions (
              prediction_id BLOB PRIMARY KEY CHECK(length(prediction_id)=16),
              subject_ref TEXT NOT NULL,
              expected_outcome_json TEXT NOT NULL CHECK(json_valid(expected_outcome_json)),
              evaluation_criteria_json TEXT NOT NULL CHECK(json_valid(evaluation_criteria_json)),
              horizon_end_ms INTEGER,
              created_at_ms INTEGER NOT NULL,
              status TEXT NOT NULL CHECK(status IN
                ('open','partially_evaluated','evaluated','cancelled'))
            ) STRICT;
            CREATE TABLE IF NOT EXISTS prediction_evaluations (
              evaluation_id BLOB PRIMARY KEY CHECK(length(evaluation_id)=16),
              prediction_id BLOB NOT NULL REFERENCES predictions(prediction_id),
              observed_outcome_ref TEXT NOT NULL,
              result TEXT NOT NULL CHECK(result IN
                ('correct','partially_correct','incorrect','inconclusive')),
              evaluator TEXT NOT NULL,
              evaluated_at_ms INTEGER NOT NULL,
              details_json TEXT CHECK(details_json IS NULL OR json_valid(details_json))
            ) STRICT;
            CREATE TABLE IF NOT EXISTS capability_catalog (
              capability_ref TEXT PRIMARY KEY,
              description TEXT NOT NULL,
              executor_ref TEXT NOT NULL,
              execution_kind TEXT NOT NULL CHECK(execution_kind='provider_instruction'),
              privacy_scope TEXT NOT NULL CHECK(privacy_scope IN ('any','public_only')),
              minimum_evidence INTEGER NOT NULL CHECK(minimum_evidence BETWEEN 0 AND 1000),
              active INTEGER NOT NULL CHECK(active IN (0,1)),
              created_at_ms INTEGER NOT NULL
            ) STRICT;
        )sql");
    } catch (...) {
        sqlite3_close(db_);
        db_ = nullptr;
        throw;
    }
}

StrategyStore::~StrategyStore() {
    if (db_) sqlite3_close(db_);
}

std::vector<StrategyCapability> StrategyStore::discover_capabilities(
    std::size_t evidence_count, int sensitivity) {
    if (sensitivity < 0 || sensitivity > 4)
        throw std::invalid_argument("capability discovery sensitivity must be between 0 and 4");
    if (evidence_count > 1000)
        throw std::invalid_argument("capability discovery evidence count exceeds the bounded contract");

    const std::array<StrategyCapability, 2> builtins{{
        {"strategy:answer_with_evidence",
         "Answer directly when retrieved experience, representation, or belief evidence exists.",
         "builtin:answer_with_evidence", "provider_instruction", "any", 1},
        {"strategy:clarify_or_abstain",
         "Clarify material ambiguity or abstain when evidence is insufficient.",
         "builtin:clarify_or_abstain", "provider_instruction", "any", 0}
    }};

    Transaction transaction(db_);
    for (const auto& capability : builtins) {
        Statement insert(db_, R"sql(
            INSERT OR IGNORE INTO capability_catalog(
              capability_ref,description,executor_ref,execution_kind,
              privacy_scope,minimum_evidence,active,created_at_ms
            ) VALUES(?1,?2,?3,?4,?5,?6,1,?7)
        )sql");
        bind_text(db_, insert.get(), 1, capability.capability_ref);
        bind_text(db_, insert.get(), 2, capability.description);
        bind_text(db_, insert.get(), 3, capability.executor_ref);
        bind_text(db_, insert.get(), 4, capability.execution_kind);
        bind_text(db_, insert.get(), 5, capability.privacy_scope);
        check(sqlite3_bind_int64(insert.get(), 6, capability.minimum_evidence), db_,
              "bind capability evidence precondition");
        check(sqlite3_bind_int64(insert.get(), 7, now_ms()), db_,
              "bind capability registration timestamp");
        check(sqlite3_step(insert.get()), db_, "persist built-in capability");
    }

    std::vector<StrategyCapability> discovered;
    Statement query(db_, R"sql(
        SELECT capability_ref,description,executor_ref,execution_kind,
               privacy_scope,minimum_evidence
        FROM capability_catalog
        WHERE active=1
          AND minimum_evidence<=?1
          AND (privacy_scope='any' OR (?2=0 AND privacy_scope='public_only'))
        ORDER BY capability_ref
    )sql");
    check(sqlite3_bind_int64(query.get(), 1, static_cast<sqlite3_int64>(evidence_count)),
          db_, "bind available evidence count");
    check(sqlite3_bind_int(query.get(), 2, sensitivity),
          db_, "bind capability privacy sensitivity");
    while (true) {
        const int rc = sqlite3_step(query.get());
        if (rc == SQLITE_DONE) break;
        check(rc, db_, "discover eligible capabilities");
        discovered.push_back({
            column_text(query.get(), 0), column_text(query.get(), 1),
            column_text(query.get(), 2), column_text(query.get(), 3),
            column_text(query.get(), 4), sqlite3_column_int64(query.get(), 5)
        });
    }
    transaction.commit();
    if (discovered.empty())
        throw std::runtime_error("capability discovery produced no eligible fallback");
    return discovered;
}

StrategyChoice StrategyStore::choose(
    const std::string& context_ref,
    std::vector<std::string> strategy_refs,
    const std::optional<StrategyGoalContext>& goal_context) {
    validate_ref(context_ref, "context reference");
    if (strategy_refs.empty() || strategy_refs.size() > 50)
        throw std::invalid_argument("provide between 1 and 50 candidate strategies");
    for (const auto& ref : strategy_refs) validate_ref(ref, "strategy reference");
    std::sort(strategy_refs.begin(), strategy_refs.end());
    if (std::adjacent_find(strategy_refs.begin(), strategy_refs.end()) != strategy_refs.end())
        throw std::invalid_argument("candidate strategy references must be unique");

    Transaction transaction(db_);
    std::vector<StrategyStats> stats;
    stats.reserve(strategy_refs.size());
    std::int64_t total_trials = 0;
    bool any_local_trials = false;
    bool any_transferred_trials = false;
    for (const auto& strategy : strategy_refs) {
        stats.push_back(read_stats(db_, context_ref, strategy));
        total_trials += stats.back().trials;
        any_local_trials = any_local_trials || stats.back().local_trials > 0;
        any_transferred_trials = any_transferred_trials || stats.back().transferred_trials > 0;
    }

    const bool use_goal = goal_context.has_value() &&
        goal_context->priority > 0.0 && goal_context->priority <= 1.0 &&
        goal_context->attention_score > 0.0 && goal_context->attention_score <= 1.0 &&
        !goal_context->utility_profiles.empty();
    std::vector<double> expected_utilities(stats.size(), 0.0);
    auto selected = stats.end();
    std::string basis = "untried";
    if (use_goal) {
        const double log_total = std::log(static_cast<double>(
            std::max<std::int64_t>(1, total_trials) + 1));
        for (std::size_t index = 0; index < stats.size(); ++index) {
            const auto profile = std::find_if(
                goal_context->utility_profiles.begin(), goal_context->utility_profiles.end(),
                [&](const StrategyUtilityProfile& candidate) {
                    return candidate.strategy_ref == stats[index].strategy_ref;
                });
            if (profile != goal_context->utility_profiles.end()) {
                expected_utilities[index] =
                    stats[index].posterior * profile->success_value -
                    (1.0 - stats[index].posterior) * profile->failure_cost -
                    profile->resource_cost;
            }
            const double exploration = std::sqrt(
                2.0 * log_total /
                static_cast<double>(std::max<std::int64_t>(1, stats[index].trials)));
            stats[index].score = stats[index].posterior + exploration +
                goal_context->attention_score * expected_utilities[index];
            if (selected == stats.end() || stats[index].score > selected->score + 1e-12)
                selected = stats.begin() + static_cast<std::ptrdiff_t>(index);
        }
        basis = any_transferred_trials
            ? "goal_weighted_ucb1_with_public_transfer"
            : "goal_weighted_ucb1";
    } else {
        for (auto it = stats.begin(); it != stats.end(); ++it) {
            if (it->trials == 0) {
                selected = it;
                break; // deterministic initial exploration of unseen alternatives
            }
        }
        if (selected == stats.end()) {
            basis = any_transferred_trials
                ? (any_local_trials ? "ucb1_with_public_transfer" : "public_transfer_ucb1")
                : "ucb1";
            const double log_total = std::log(static_cast<double>(
                std::max<std::int64_t>(1, total_trials)));
            selected = stats.begin();
            selected->score = selected->posterior +
                std::sqrt(2.0 * log_total / static_cast<double>(selected->trials));
            for (auto it = std::next(stats.begin()); it != stats.end(); ++it) {
                it->score = it->posterior +
                    std::sqrt(2.0 * log_total / static_cast<double>(it->trials));
                if (it->score > selected->score + 1e-12) selected = it;
            }
        } else {
            selected->score = 0.0;
        }
    }
    const auto selected_index = static_cast<std::size_t>(std::distance(stats.begin(), selected));
    const double selected_expected_utility = expected_utilities[selected_index];
    const IdBytes prediction_bytes = make_id();
    const std::string prediction_id = format_id(prediction_bytes);
    const std::string expected_prefix =
        "{\"kind\":\"strategy_success\",\"context_ref\":\"" +
        json_escape(context_ref) + "\",\"strategy_ref\":\"" +
        json_escape(selected->strategy_ref) + "\",\"success_probability\":" +
        std::to_string(selected->posterior) + ",\"successes\":" +
        std::to_string(selected->successes) + ",\"trials\":" +
        std::to_string(selected->trials) + ",\"local_successes\":" +
        std::to_string(selected->local_successes) + ",\"local_trials\":" +
        std::to_string(selected->local_trials) + ",\"transferred_successes\":" +
        std::to_string(selected->transferred_successes) + ",\"transferred_trials\":" +
        std::to_string(selected->transferred_trials) + ",\"selection_score\":" +
        std::to_string(selected->score) + ",\"selection_basis\":\"" + basis + "\"";
    std::string expected_goal_fields;
    if (use_goal) {
        expected_goal_fields =
            ",\"goal_id\":\"" + json_escape(goal_context->goal_id) +
            "\",\"goal_revision\":" + std::to_string(goal_context->revision) +
            ",\"goal_priority\":" + std::to_string(goal_context->priority) +
            ",\"goal_attention_score\":" + std::to_string(goal_context->attention_score) +
            ",\"goal_expected_utility\":" + std::to_string(selected_expected_utility);
    }
    const std::string expected = expected_prefix + expected_goal_fields + "}";
    const std::string criteria = use_goal
        ? "{\"metric\":\"binary_success\",\"posterior\":\"Beta(1,1)\","
          "\"selection_policy\":\"goal_weighted_UCB1\","
          "\"goal_utility_formula\":\"p*success_value-(1-p)*failure_cost-resource_cost\","
          "\"attention_weight\":\"priority_times_query_relevance\","
          "\"public_transfer_scope\":\"aggregate_public_outcomes_only\","
          "\"strategy_policy_version\":\"goal_utility_v1\"}"
        : "{\"metric\":\"binary_success\",\"posterior\":\"Beta(1,1)\","
          "\"selection_policy\":\"UCB1_with_initial_untried_exploration\","
          "\"public_transfer_scope\":\"aggregate_public_outcomes_only\","
          "\"strategy_policy_version\":\"public_transfer_v2\"}";

    Statement insert(db_, R"sql(
        INSERT INTO predictions(
          prediction_id,subject_ref,expected_outcome_json,evaluation_criteria_json,
          horizon_end_ms,created_at_ms,status
        ) VALUES(?1,'strategy-selection',?2,?3,NULL,?4,'open')
    )sql");
    bind_id(db_, insert.get(), 1, prediction_bytes);
    bind_text(db_, insert.get(), 2, expected);
    bind_text(db_, insert.get(), 3, criteria);
    check(sqlite3_bind_int64(insert.get(), 4, now_ms()), db_, "bind prediction timestamp");
    check(sqlite3_step(insert.get()), db_, "persist strategy prediction");
    transaction.commit();

    return StrategyChoice{
        prediction_id, context_ref, selected->strategy_ref, selected->posterior,
        selected->score, selected->successes, selected->trials,
        selected->local_successes, selected->local_trials,
        selected->transferred_successes, selected->transferred_trials, basis,
        use_goal ? goal_context->goal_id : std::string{},
        use_goal ? goal_context->revision : 0,
        use_goal ? goal_context->priority : 0.0,
        use_goal ? goal_context->attention_score : 0.0,
        selected_expected_utility
    };
}

void StrategyStore::validate_public_prediction(const std::string& prediction_id) const {
    const IdBytes prediction_bytes = parse_id(prediction_id, "prediction ID");
    Statement query(db_, R"sql(
        SELECT json_extract(expected_outcome_json,'$.context_ref'),status
        FROM predictions WHERE prediction_id=?1 AND subject_ref='strategy-selection'
    )sql");
    bind_id(db_, query.get(), 1, prediction_bytes);
    const int rc = sqlite3_step(query.get());
    if (rc == SQLITE_DONE) throw std::runtime_error("prediction not found");
    check(rc, db_, "validate public strategy prediction");
    if (column_text(query.get(), 1) != "open")
        throw std::runtime_error("prediction is not open for outcome evaluation");
    const auto context = column_text(query.get(), 0);
    if (context.rfind("cognition-chat-v1:non-public:", 0) == 0)
        throw std::runtime_error("non-public cognition predictions cannot update shared strategy learning");
}

void StrategyStore::cancel_prediction(const std::string& prediction_id) {
    const IdBytes prediction_bytes = parse_id(prediction_id, "prediction ID");
    Transaction transaction(db_);
    Statement update(db_, "UPDATE predictions SET status='cancelled' WHERE prediction_id=?1 AND subject_ref='strategy-selection' AND status='open'");
    bind_id(db_, update.get(), 1, prediction_bytes);
    check(sqlite3_step(update.get()), db_, "cancel unexecuted strategy prediction");
    if (sqlite3_changes(db_) != 1)
        throw std::runtime_error("prediction is not open for cancellation");
    transaction.commit();
}

StrategyOutcome StrategyStore::record_outcome(
    const std::string& prediction_id,
    const std::string& experience_id,
    const std::string& outcome) {
    const IdBytes prediction_bytes = parse_id(prediction_id, "prediction ID");
    const IdBytes experience_bytes = parse_id(experience_id, "experience ID");
    if (outcome != "success" && outcome != "failure")
        throw std::invalid_argument("outcome must be success or failure");

    Transaction transaction(db_);
    std::string source_type;
    std::string provenance_ref;
    int sensitivity = 0;
    {
        Statement experience(db_, R"sql(
            SELECT source_type,provenance_ref,sensitivity FROM experiences
            WHERE experience_id=?1 AND retention_state='active'
        )sql");
        bind_id(db_, experience.get(), 1, experience_bytes);
        const int rc = sqlite3_step(experience.get());
        if (rc == SQLITE_DONE) throw std::runtime_error("active outcome experience not found");
        check(rc, db_, "read outcome experience");
        source_type = column_text(experience.get(), 0);
        provenance_ref = column_text(experience.get(), 1);
        sensitivity = sqlite3_column_int(experience.get(), 2);
        if (sensitivity != 0)
            throw std::runtime_error("non-public outcome experience cannot be used for shared strategy learning");
    }

    std::string context_ref;
    std::string strategy_ref;
    double probability = 0.0;
    {
        Statement prediction(db_, R"sql(
            SELECT json_extract(expected_outcome_json,'$.context_ref'),
                   json_extract(expected_outcome_json,'$.strategy_ref'),
                   json_extract(expected_outcome_json,'$.success_probability'), status
            FROM predictions WHERE prediction_id=?1 AND subject_ref='strategy-selection'
        )sql");
        bind_id(db_, prediction.get(), 1, prediction_bytes);
        const int rc = sqlite3_step(prediction.get());
        if (rc == SQLITE_DONE) throw std::runtime_error("prediction not found");
        check(rc, db_, "read strategy prediction");
        context_ref = column_text(prediction.get(), 0);
        if (context_ref.rfind("cognition-chat-v1:non-public:", 0) == 0)
            throw std::runtime_error("non-public cognition predictions cannot update shared strategy learning");
        strategy_ref = column_text(prediction.get(), 1);
        probability = sqlite3_column_double(prediction.get(), 2);
        if (column_text(prediction.get(), 3) != "open")
            throw std::runtime_error("prediction is not open for outcome evaluation");
    }

    {
        Statement reused(db_, R"sql(
            SELECT 1
            FROM prediction_evaluations e
            JOIN predictions p ON p.prediction_id=e.prediction_id
            WHERE p.subject_ref='strategy-selection'
              AND e.observed_outcome_ref=?1
            LIMIT 1
        )sql");
        bind_text(db_, reused.get(), 1, "experience:" + format_id(experience_bytes));
        const int rc = sqlite3_step(reused.get());
        if (rc == SQLITE_ROW)
            throw std::runtime_error("outcome experience has already been used for strategy learning");
        check(rc, db_, "check reused strategy evidence");
    }

    // Outcome labels must be attached to evidence explicitly created for this
    // prediction. A generic public experience is not attributable merely
    // because a caller supplies its ID and labels it success/failure.
    const std::string expected_provenance = "prediction:" + format_id(prediction_bytes);
    if (source_type != "strategy_feedback" && source_type != "strategy_evaluation")
        throw std::runtime_error("outcome experience must be a strategy evaluation or feedback record");
    if (provenance_ref != expected_provenance)
        throw std::runtime_error("outcome experience provenance must reference the evaluated prediction");

    const IdBytes evaluation_bytes = make_id();
    const double observed_success = outcome == "success" ? 1.0 : 0.0;
    const double brier_score = (probability - observed_success) * (probability - observed_success);
    const std::string details =
        "{\"outcome\":\"" + outcome + "\",\"experience_id\":\"" +
        format_id(experience_bytes) + "\",\"source_type\":\"" +
        json_escape(source_type) + "\",\"provenance_ref\":\"" +
        json_escape(provenance_ref) + "\",\"sensitivity\":" +
        std::to_string(sensitivity) + ",\"classification\":\"caller_supplied\","
        "\"brier_score\":" + std::to_string(brier_score) + "}";
    const std::string result = outcome == "success" ? "correct" : "incorrect";
    {
        Statement insert(db_, R"sql(
            INSERT INTO prediction_evaluations(
              evaluation_id,prediction_id,observed_outcome_ref,result,evaluator,
              evaluated_at_ms,details_json
            ) VALUES(?1,?2,?3,?4,'caller_classified',?5,?6)
        )sql");
        bind_id(db_, insert.get(), 1, evaluation_bytes);
        bind_id(db_, insert.get(), 2, prediction_bytes);
        bind_text(db_, insert.get(), 3, "experience:" + format_id(experience_bytes));
        bind_text(db_, insert.get(), 4, result);
        check(sqlite3_bind_int64(insert.get(), 5, now_ms()), db_, "bind evaluation timestamp");
        bind_text(db_, insert.get(), 6, details);
        check(sqlite3_step(insert.get()), db_, "persist prediction evaluation");
    }
    {
        Statement update(db_, "UPDATE predictions SET status='evaluated' WHERE prediction_id=?1 AND status='open'");
        bind_id(db_, update.get(), 1, prediction_bytes);
        check(sqlite3_step(update.get()), db_, "close evaluated prediction");
        if (sqlite3_changes(db_) != 1)
            throw std::runtime_error("prediction changed during outcome evaluation");
    }
    transaction.commit();

    return StrategyOutcome{
        format_id(prediction_bytes), format_id(experience_bytes), context_ref,
        strategy_ref, outcome, result, probability, brier_score
    };
}

}  // namespace aurions
