#include "aurions/goal_store.hpp"

#include <sqlite3.h>

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <chrono>
#include <set>
#include <stdexcept>
#include <string_view>
#include <utility>
#include <vector>

namespace aurions {
namespace {

using IdBytes = std::array<unsigned char, 16>;

[[nodiscard]] std::int64_t now_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

[[nodiscard]] std::string column_text(sqlite3_stmt* statement, int column) {
    const auto* value = sqlite3_column_text(statement, column);
    const int size = sqlite3_column_bytes(statement, column);
    return value ? std::string(reinterpret_cast<const char*>(value), static_cast<std::size_t>(size))
                 : std::string{};
}

void check(int rc, sqlite3* db, const char* operation) {
    if (rc != SQLITE_OK && rc != SQLITE_ROW && rc != SQLITE_DONE) {
        throw std::runtime_error(std::string(operation) + ": " + sqlite3_errmsg(db));
    }
}

class Statement final {
public:
    Statement(sqlite3* db, const char* sql) : db_(db) {
        check(sqlite3_prepare_v2(db_, sql, -1, &statement_, nullptr), db_, "prepare goal statement");
    }
    ~Statement() { if (statement_) sqlite3_finalize(statement_); }
    Statement(const Statement&) = delete;
    Statement& operator=(const Statement&) = delete;
    sqlite3_stmt* get() const noexcept { return statement_; }
private:
    sqlite3* db_{};
    sqlite3_stmt* statement_{};
};

class Transaction final {
public:
    explicit Transaction(sqlite3* db) : db_(db) {
        check(sqlite3_exec(db_, "BEGIN IMMEDIATE", nullptr, nullptr, nullptr), db_, "begin goal transaction");
    }
    ~Transaction() {
        if (!committed_) sqlite3_exec(db_, "ROLLBACK", nullptr, nullptr, nullptr);
    }
    void commit() {
        check(sqlite3_exec(db_, "COMMIT", nullptr, nullptr, nullptr), db_, "commit goal transaction");
        committed_ = true;
    }
private:
    sqlite3* db_{};
    bool committed_{};
};

[[nodiscard]] IdBytes make_id() {
    IdBytes id{};
    sqlite3_randomness(static_cast<int>(id.size()), id.data());
    id[6] = static_cast<unsigned char>((id[6] & 0x0fU) | 0x40U);
    id[8] = static_cast<unsigned char>((id[8] & 0x3fU) | 0x80U);
    return id;
}

[[nodiscard]] std::string format_id(const IdBytes& id) {
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    result.reserve(36);
    for (std::size_t i = 0; i < id.size(); ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) result.push_back('-');
        result.push_back(hex[(id[i] >> 4U) & 0x0fU]);
        result.push_back(hex[id[i] & 0x0fU]);
    }
    return result;
}

[[nodiscard]] IdBytes parse_id(std::string_view value) {
    if (value.size() != 36) throw std::invalid_argument("goal ID must be a UUID");
    IdBytes id{};
    std::size_t output = 0;
    int high = -1;
    for (std::size_t i = 0; i < value.size(); ++i) {
        const char ch = value[i];
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (ch != '-') throw std::invalid_argument("goal ID must be a UUID");
            continue;
        }
        int digit = -1;
        if (ch >= '0' && ch <= '9') digit = ch - '0';
        else if (ch >= 'a' && ch <= 'f') digit = ch - 'a' + 10;
        else if (ch >= 'A' && ch <= 'F') digit = ch - 'A' + 10;
        if (digit < 0) throw std::invalid_argument("goal ID must be a UUID");
        if (high < 0) high = digit;
        else {
            if (output >= id.size()) throw std::invalid_argument("goal ID must be a UUID");
            id[output++] = static_cast<unsigned char>((high << 4) | digit);
            high = -1;
        }
    }
    if (output != id.size() || high >= 0)
        throw std::invalid_argument("goal ID must be a UUID");
    return id;
}

void bind_text(sqlite3* db, sqlite3_stmt* statement, int index, const std::string& value) {
    check(sqlite3_bind_text(statement, index, value.data(),
                            static_cast<int>(value.size()), SQLITE_TRANSIENT),
          db, "bind goal text");
}

void bind_id(sqlite3* db, sqlite3_stmt* statement, int index, const IdBytes& id) {
    check(sqlite3_bind_blob(statement, index, id.data(),
                            static_cast<int>(id.size()), SQLITE_TRANSIENT),
          db, "bind goal ID");
}

[[nodiscard]] bool json_valid(sqlite3* db, const std::string& value) {
    Statement statement(db, "SELECT json_valid(?1)");
    bind_text(db, statement.get(), 1, value);
    check(sqlite3_step(statement.get()), db, "validate goal constraints JSON");
    return sqlite3_column_int(statement.get(), 0) == 1;
}

void validate_constraints(sqlite3* db, const std::string& constraints_json) {
    if (constraints_json.empty() || constraints_json.size() > 8192 ||
        !json_valid(db, constraints_json))
        throw std::invalid_argument("goal constraints must be valid JSON of at most 8192 bytes");
    Statement type(db, "SELECT json_type(?1,'$.strategy_utility')");
    bind_text(db, type.get(), 1, constraints_json);
    check(sqlite3_step(type.get()), db, "inspect goal utility profile");
    const auto utility_type = column_text(type.get(), 0);
    if (utility_type.empty()) return;
    if (utility_type != "array")
        throw std::invalid_argument("goal strategy_utility must be a JSON array");

    Statement profiles(db, R"sql(
      SELECT json_extract(value,'$.strategy_ref'),
             json_type(value,'$.success_value'), json_extract(value,'$.success_value'),
             json_type(value,'$.failure_cost'), json_extract(value,'$.failure_cost'),
             json_type(value,'$.resource_cost'), json_extract(value,'$.resource_cost')
      FROM json_each(?1,'$.strategy_utility')
    )sql");
    bind_text(db, profiles.get(), 1, constraints_json);
    std::set<std::string> refs;
    std::size_t count = 0;
    while (true) {
        const int rc = sqlite3_step(profiles.get());
        if (rc == SQLITE_DONE) break;
        check(rc, db, "validate goal strategy utility profile");
        if (++count > 50) throw std::invalid_argument("goal supports at most 50 strategy utility profiles");
        const auto strategy_ref = column_text(profiles.get(), 0);
        if (strategy_ref.empty() || strategy_ref.size() > 256 || !refs.insert(strategy_ref).second)
            throw std::invalid_argument("goal strategy utility references must be non-empty and unique");
        for (const int type_column : {1, 3, 5}) {
            const auto number_type = column_text(profiles.get(), type_column);
            if (number_type != "integer" && number_type != "real")
                throw std::invalid_argument("goal utility values must be finite JSON numbers");
        }
        for (const int value_column : {2, 4, 6}) {
            const double value = sqlite3_column_double(profiles.get(), value_column);
            if (!std::isfinite(value) || value < 0.0 || value > 1.0)
                throw std::invalid_argument("goal utility values must be in [0,1]");
        }
    }
    if (count == 0) throw std::invalid_argument("goal strategy_utility cannot be an empty array");
}

[[nodiscard]] bool valid_state(std::string_view state) {
    return state == "proposed" || state == "active" || state == "paused" ||
           state == "completed" || state == "abandoned" || state == "blocked";
}

[[nodiscard]] std::vector<std::string> query_tokens(std::string_view value) {
    static const std::set<std::string> stop_words{
        "the", "and", "for", "this", "that", "what", "how", "with", "from",
        "into", "about", "are", "was", "were", "has", "have", "does"
    };
    std::vector<std::string> tokens;
    std::string current;
    auto flush = [&] {
        if (current.size() >= 3 && !stop_words.contains(current) &&
            std::find(tokens.begin(), tokens.end(), current) == tokens.end())
            tokens.push_back(current);
        current.clear();
    };
    for (const unsigned char ch : value) {
        if (std::isalnum(ch)) current.push_back(static_cast<char>(std::tolower(ch)));
        else flush();
    }
    flush();
    return tokens;
}

[[nodiscard]] GoalSnapshot read_goal(sqlite3_stmt* statement) {
    return GoalSnapshot{
        column_text(statement, 0),
        sqlite3_column_int(statement, 1),
        column_text(statement, 2),
        column_text(statement, 3),
        sqlite3_column_double(statement, 4),
        column_text(statement, 5),
        column_text(statement, 6),
        sqlite3_column_int64(statement, 7),
        0.0
    };
}

}  // namespace

GoalStore::GoalStore(const std::filesystem::path& database_path) {
    const auto parent = database_path.parent_path();
    if (!parent.empty()) std::filesystem::create_directories(parent);
    const int rc = sqlite3_open_v2(database_path.string().c_str(), &db_,
                                   SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_FULLMUTEX,
                                   nullptr);
    if (rc != SQLITE_OK) {
        const std::string message = db_ ? sqlite3_errmsg(db_) : "unknown SQLite error";
        if (db_) sqlite3_close(db_);
        db_ = nullptr;
        throw std::runtime_error("open goal database: " + message);
    }
    sqlite3_busy_timeout(db_, 5000);
    check(sqlite3_exec(db_, "PRAGMA foreign_keys=ON", nullptr, nullptr, nullptr), db_, "enable goal foreign keys");
    check(sqlite3_exec(db_, "PRAGMA journal_mode=WAL", nullptr, nullptr, nullptr), db_, "enable goal WAL");
    check(sqlite3_exec(db_, R"sql(
      CREATE TABLE IF NOT EXISTS goals (
        goal_id BLOB PRIMARY KEY CHECK(length(goal_id)=16),
        created_at_ms INTEGER NOT NULL,
        updated_at_ms INTEGER NOT NULL
      ) STRICT;
      CREATE TABLE IF NOT EXISTS goal_revisions (
        goal_id BLOB NOT NULL REFERENCES goals(goal_id),
        revision INTEGER NOT NULL CHECK(revision>0),
        description TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('proposed','active','paused','completed','abandoned','blocked')),
        priority REAL NOT NULL,
        constraints_json TEXT NOT NULL CHECK(json_valid(constraints_json)),
        reason_ref TEXT,
        created_at_ms INTEGER NOT NULL,
        PRIMARY KEY(goal_id,revision)
      ) STRICT;
    )sql", nullptr, nullptr, nullptr), db_, "create goal tables");
}

GoalStore::~GoalStore() {
    if (db_) sqlite3_close(db_);
}

GoalSnapshot GoalStore::create(
    const std::string& description,
    double priority,
    const std::string& constraints_json,
    const std::string& reason_ref) {
    if (description.empty() || description.size() > 2048)
        throw std::invalid_argument("goal description must contain 1-2048 bytes");
    if (!std::isfinite(priority) || priority < 0.0 || priority > 1.0)
        throw std::invalid_argument("goal priority must be in [0,1]");
    if (reason_ref.size() > 512) throw std::invalid_argument("goal reason reference exceeds 512 bytes");
    validate_constraints(db_, constraints_json);

    const IdBytes id = make_id();
    const auto timestamp = now_ms();
    Transaction transaction(db_);
    Statement insert_goal(db_, "INSERT INTO goals(goal_id,created_at_ms,updated_at_ms) VALUES(?1,?2,?2)");
    bind_id(db_, insert_goal.get(), 1, id);
    check(sqlite3_bind_int64(insert_goal.get(), 2, timestamp), db_, "bind goal creation time");
    check(sqlite3_step(insert_goal.get()), db_, "insert goal identity");

    Statement insert_revision(db_, R"sql(
      INSERT INTO goal_revisions(
        goal_id,revision,description,state,priority,constraints_json,reason_ref,created_at_ms
      ) VALUES(?1,1,?2,'active',?3,?4,?5,?6)
    )sql");
    bind_id(db_, insert_revision.get(), 1, id);
    bind_text(db_, insert_revision.get(), 2, description);
    check(sqlite3_bind_double(insert_revision.get(), 3, priority), db_, "bind goal priority");
    bind_text(db_, insert_revision.get(), 4, constraints_json);
    if (reason_ref.empty()) sqlite3_bind_null(insert_revision.get(), 5);
    else bind_text(db_, insert_revision.get(), 5, reason_ref);
    check(sqlite3_bind_int64(insert_revision.get(), 6, timestamp), db_, "bind goal revision time");
    check(sqlite3_step(insert_revision.get()), db_, "insert goal revision");
    transaction.commit();
    return get(format_id(id));
}

GoalSnapshot GoalStore::revise(
    const std::string& goal_id,
    int expected_revision,
    const std::string& state,
    double priority,
    const std::string& constraints_json,
    const std::string& reason_ref) {
    if (expected_revision < 1) throw std::invalid_argument("expected goal revision must be positive");
    if (!valid_state(state)) throw std::invalid_argument("unsupported goal state");
    if (!std::isfinite(priority) || priority < 0.0 || priority > 1.0)
        throw std::invalid_argument("goal priority must be in [0,1]");
    if (reason_ref.size() > 512) throw std::invalid_argument("goal reason reference exceeds 512 bytes");
    validate_constraints(db_, constraints_json);
    const IdBytes id = parse_id(goal_id);

    Transaction transaction(db_);
    Statement current(db_, "SELECT max(revision) FROM goal_revisions WHERE goal_id=?1");
    bind_id(db_, current.get(), 1, id);
    check(sqlite3_step(current.get()), db_, "read current goal revision");
    if (sqlite3_column_type(current.get(), 0) == SQLITE_NULL)
        throw std::runtime_error("goal not found");
    const int current_revision = sqlite3_column_int(current.get(), 0);
    if (current_revision != expected_revision)
        throw std::runtime_error("goal revision conflict; refresh before revising");

    const int next_revision = current_revision + 1;
    const auto timestamp = now_ms();
    Statement insert_revision(db_, R"sql(
      INSERT INTO goal_revisions(
        goal_id,revision,description,state,priority,constraints_json,reason_ref,created_at_ms
      )
      SELECT goal_id,?2,description,?3,?4,?5,?6,?7
      FROM goal_revisions WHERE goal_id=?1 AND revision=?8
    )sql");
    bind_id(db_, insert_revision.get(), 1, id);
    check(sqlite3_bind_int(insert_revision.get(), 2, next_revision), db_, "bind next goal revision");
    bind_text(db_, insert_revision.get(), 3, state);
    check(sqlite3_bind_double(insert_revision.get(), 4, priority), db_, "bind revised goal priority");
    bind_text(db_, insert_revision.get(), 5, constraints_json);
    if (reason_ref.empty()) sqlite3_bind_null(insert_revision.get(), 6);
    else bind_text(db_, insert_revision.get(), 6, reason_ref);
    check(sqlite3_bind_int64(insert_revision.get(), 7, timestamp), db_, "bind revised goal time");
    check(sqlite3_bind_int(insert_revision.get(), 8, expected_revision), db_, "bind expected goal revision");
    check(sqlite3_step(insert_revision.get()), db_, "insert goal revision");
    if (sqlite3_changes(db_) != 1) throw std::runtime_error("goal revision source row is missing");

    Statement update_goal(db_, "UPDATE goals SET updated_at_ms=?2 WHERE goal_id=?1");
    bind_id(db_, update_goal.get(), 1, id);
    check(sqlite3_bind_int64(update_goal.get(), 2, timestamp), db_, "bind goal update time");
    check(sqlite3_step(update_goal.get()), db_, "update goal timestamp");
    transaction.commit();
    return get(goal_id);
}

GoalSnapshot GoalStore::get(const std::string& goal_id) const {
    const IdBytes id = parse_id(goal_id);
    Statement query(db_, R"sql(
      SELECT lower(hex(g.goal_id)),r.revision,r.description,r.state,r.priority,
             r.constraints_json,coalesce(r.reason_ref,''),r.created_at_ms
      FROM goals g JOIN goal_revisions r ON r.goal_id=g.goal_id
      WHERE g.goal_id=?1
        AND r.revision=(SELECT max(latest.revision) FROM goal_revisions latest WHERE latest.goal_id=g.goal_id)
    )sql");
    bind_id(db_, query.get(), 1, id);
    const int rc = sqlite3_step(query.get());
    if (rc == SQLITE_DONE) throw std::runtime_error("goal not found");
    check(rc, db_, "read goal");
    auto result = read_goal(query.get());
    // Restore UUID separators for public IDs.
    const auto hex = result.id;
    result.id = hex.substr(0,8) + "-" + hex.substr(8,4) + "-" + hex.substr(12,4) +
                "-" + hex.substr(16,4) + "-" + hex.substr(20,12);
    return result;
}

std::vector<GoalSnapshot> GoalStore::list_all() const {
    Statement query(db_, R"sql(
      SELECT lower(hex(g.goal_id)),r.revision,r.description,r.state,r.priority,
             r.constraints_json,coalesce(r.reason_ref,''),r.created_at_ms
      FROM goals g JOIN goal_revisions r ON r.goal_id=g.goal_id
      WHERE r.revision=(SELECT max(latest.revision) FROM goal_revisions latest WHERE latest.goal_id=g.goal_id)
      ORDER BY r.priority DESC,r.created_at_ms DESC
    )sql");
    std::vector<GoalSnapshot> results;
    while (true) {
        const int rc = sqlite3_step(query.get());
        if (rc == SQLITE_DONE) break;
        check(rc, db_, "list goals");
        auto result = read_goal(query.get());
        const auto hex = result.id;
        result.id = hex.substr(0,8) + "-" + hex.substr(8,4) + "-" + hex.substr(12,4) +
                    "-" + hex.substr(16,4) + "-" + hex.substr(20,12);
        results.push_back(std::move(result));
    }
    return results;
}

std::vector<GoalSnapshot> GoalStore::list_active() const {
    auto results = list_all();
    results.erase(std::remove_if(results.begin(), results.end(),
        [](const GoalSnapshot& goal) { return goal.state != "active"; }), results.end());
    return results;
}

std::vector<GoalSnapshot> GoalStore::search(const std::string& query, std::size_t limit) const {
    if (limit == 0 || limit > 50) throw std::invalid_argument("goal search limit must be in [1,50]");
    const auto tokens = query_tokens(query);
    if (tokens.empty()) return {};
    auto candidates = list_active();
    for (auto& goal : candidates) {
        const auto description = query_tokens(goal.description);
        std::size_t overlap = 0;
        for (const auto& token : tokens)
            if (std::find(description.begin(), description.end(), token) != description.end()) ++overlap;
        if (overlap == 0) {
            goal.attention_score = 0.0;
            continue;
        }
        const double relevance = static_cast<double>(overlap) / static_cast<double>(tokens.size());
        goal.attention_score = goal.priority * relevance;
    }
    candidates.erase(std::remove_if(candidates.begin(), candidates.end(),
        [](const GoalSnapshot& goal) { return goal.attention_score <= 0.0; }), candidates.end());
    std::sort(candidates.begin(), candidates.end(), [](const GoalSnapshot& left, const GoalSnapshot& right) {
        if (std::abs(left.attention_score - right.attention_score) > 1e-12)
            return left.attention_score > right.attention_score;
        if (std::abs(left.priority - right.priority) > 1e-12)
            return left.priority > right.priority;
        return left.created_at_ms > right.created_at_ms;
    });
    if (candidates.size() > limit) candidates.resize(limit);
    return candidates;
}

StrategyGoalContext GoalStore::decision_context(const GoalSnapshot& goal) const {
    if (goal.state != "active" || goal.priority <= 0.0 || goal.attention_score <= 0.0)
        throw std::invalid_argument("goal is not eligible for decision attention");
    StrategyGoalContext context;
    context.goal_id = goal.id;
    context.revision = goal.revision;
    context.priority = goal.priority;
    context.attention_score = goal.attention_score;
    Statement profiles(db_, R"sql(
      SELECT json_extract(value,'$.strategy_ref'),
             json_extract(value,'$.success_value'),
             json_extract(value,'$.failure_cost'),
             json_extract(value,'$.resource_cost')
      FROM json_each(?1,'$.strategy_utility')
    )sql");
    bind_text(db_, profiles.get(), 1, goal.constraints_json);
    while (true) {
        const int rc = sqlite3_step(profiles.get());
        if (rc == SQLITE_DONE) break;
        check(rc, db_, "read goal strategy utility profiles");
        context.utility_profiles.push_back(StrategyUtilityProfile{
            column_text(profiles.get(), 0),
            sqlite3_column_double(profiles.get(), 1),
            sqlite3_column_double(profiles.get(), 2),
            sqlite3_column_double(profiles.get(), 3)
        });
    }
    return context;
}

}  // namespace aurions
