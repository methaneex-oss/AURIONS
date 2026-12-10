#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

#include "aurions/strategy_store.hpp"

struct sqlite3;

namespace aurions {

struct GoalSnapshot {
    std::string id;
    int revision{};
    std::string description;
    std::string state;
    double priority{};
    std::string constraints_json;
    std::string reason_ref;
    std::int64_t created_at_ms{};
    double attention_score{};
};

class GoalStore final {
public:
    explicit GoalStore(const std::filesystem::path& database_path);
    ~GoalStore();

    GoalStore(const GoalStore&) = delete;
    GoalStore& operator=(const GoalStore&) = delete;

    [[nodiscard]] GoalSnapshot create(
        const std::string& description,
        double priority,
        const std::string& constraints_json,
        const std::string& reason_ref);

    [[nodiscard]] GoalSnapshot revise(
        const std::string& goal_id,
        int expected_revision,
        const std::string& state,
        double priority,
        const std::string& constraints_json,
        const std::string& reason_ref);

    [[nodiscard]] GoalSnapshot get(const std::string& goal_id) const;
    [[nodiscard]] std::vector<GoalSnapshot> list_all() const;
    [[nodiscard]] std::vector<GoalSnapshot> list_active() const;
    [[nodiscard]] std::vector<GoalSnapshot> search(
        const std::string& query, std::size_t limit = 8) const;
    [[nodiscard]] StrategyGoalContext decision_context(const GoalSnapshot& goal) const;

private:
    sqlite3* db_{};
};

}  // namespace aurions
