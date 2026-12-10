#include "aurions/experience_store.hpp"
#include "aurions/goal_store.hpp"
#include "aurions/strategy_store.hpp"

#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

template <typename Fn>
void require_throws(Fn&& fn, const char* message) {
    bool threw = false;
    try { fn(); } catch (const std::exception&) { threw = true; }
    require(threw, message);
}

const std::string risk_averse = R"json({
  "strategy_utility":[
    {"strategy_ref":"strategy:answer_with_evidence","success_value":0.2,"failure_cost":1.0,"resource_cost":0.1},
    {"strategy_ref":"strategy:clarify_or_abstain","success_value":0.9,"failure_cost":0.0,"resource_cost":0.1}
  ]
})json";

const std::string answer_first = R"json({
  "strategy_utility":[
    {"strategy_ref":"strategy:answer_with_evidence","success_value":1.0,"failure_cost":0.0,"resource_cost":0.0},
    {"strategy_ref":"strategy:clarify_or_abstain","success_value":0.0,"failure_cost":1.0,"resource_cost":0.0}
  ]
})json";

}  // namespace

int main() {
    const auto database = std::filesystem::temp_directory_path() /
        ("aurions-goal-store-" + std::to_string(
            std::filesystem::file_time_type::clock::now().time_since_epoch().count()) + ".sqlite3");
    std::filesystem::remove(database);
    try {
        std::string goal_id;
        {
            aurions::ExperienceStore experiences(database);
            aurions::GoalStore goals(database);
            aurions::StrategyStore strategies(database);

            const auto created = goals.create(
                "Budget report risk control", 1.0, risk_averse, "fixture:director-goal");
            goal_id = created.id;
            require(created.revision == 1 && created.state == "active",
                    "new goal must be active at revision one");

            const auto relevant = goals.search(
                "Evaluate the best response strategy for this budget report.", 8);
            require(relevant.size() == 1, "matching active goal must receive attention");
            require(relevant[0].id == goal_id, "attention must select the matching goal");
            require(relevant[0].attention_score > 0.0 && relevant[0].attention_score <= 1.0,
                    "attention score must be normalized");
            const auto risk_context = goals.decision_context(relevant[0]);

            const std::vector<std::string> candidates{
                "strategy:answer_with_evidence", "strategy:clarify_or_abstain"
            };
            const auto cautious = strategies.choose(
                "cognition-chat-v1:public:local", candidates, risk_context);
            require(cautious.strategy_ref == "strategy:clarify_or_abstain",
                    "risk-averse goal utility must select clarification");
            require(cautious.goal_id == goal_id && cautious.goal_revision == 1,
                    "prediction must retain selected goal identity and revision");
            require(cautious.goal_attention_score > 0.0,
                    "decision must retain goal attention score");
            require(cautious.goal_expected_utility > 0.0,
                    "selected clarification strategy must have positive expected utility");

            const auto revised = goals.revise(
                goal_id, 1, "active", 1.0, answer_first, "fixture:goal-revision-2");
            require(revised.revision == 2, "goal revision must increment monotonically");
            const auto revised_match = goals.search(
                "Evaluate the best response strategy for this budget report.", 8);
            const auto answer_context = goals.decision_context(revised_match.front());
            const auto answer = strategies.choose(
                "cognition-chat-v1:public:local", candidates, answer_context);
            require(answer.strategy_ref == "strategy:answer_with_evidence",
                    "revised goal utility must change the subsequent strategy");
            require(answer.goal_revision == 2,
                    "subsequent decision must reference the new goal revision");

            const auto paused = goals.revise(
                goal_id, 2, "paused", 1.0, risk_averse, "fixture:goal-paused");
            require(paused.revision == 3 && paused.state == "paused",
                    "goal pause must create an immutable revision");
            require(goals.search(
                "Evaluate the best response strategy for this budget report.", 8).empty(),
                "paused goal must not receive attention");
            const auto default_choice = strategies.choose(
                "cognition-chat-v1:public:local", candidates);
            require(default_choice.strategy_ref == "strategy:answer_with_evidence",
                    "inactive goal must not influence default strategy selection");
            require(default_choice.goal_id.empty() && default_choice.goal_revision == 0,
                    "decision without an active goal must not claim goal provenance");

            require_throws([&] {
                (void)goals.revise(goal_id, 2, "active", 1.0, risk_averse, "stale");
            }, "stale goal revision must be rejected");
            require_throws([&] {
                (void)goals.create("Invalid priority", 1.1, "{}", "fixture:invalid");
            }, "out-of-range goal priority must be rejected");
            require_throws([&] {
                (void)goals.create(
                    "Invalid utility", 1.0,
                    R"json({"strategy_utility":[{"strategy_ref":"strategy:answer_with_evidence","success_value":1.5,"failure_cost":0,"resource_cost":0}]})json",
                    "fixture:invalid");
            }, "out-of-range utility values must be rejected");
            require_throws([&] {
                (void)goals.create(
                    "Duplicate utilities", 1.0,
                    R"json({"strategy_utility":[{"strategy_ref":"strategy:answer_with_evidence","success_value":1,"failure_cost":0,"resource_cost":0},{"strategy_ref":"strategy:answer_with_evidence","success_value":1,"failure_cost":0,"resource_cost":0}]})json",
                    "fixture:invalid");
            }, "duplicate strategy utility profiles must be rejected");
        }
        {
            aurions::GoalStore restarted(database);
            const auto persisted = restarted.get(goal_id);
            require(persisted.revision == 3 && persisted.state == "paused",
                    "latest goal revision and state must survive process restart");
            require(restarted.list_all().size() == 1,
                    "goal identity must remain durable across restart");
        }
        std::filesystem::remove(database);
        std::filesystem::remove(database.string() + "-wal");
        std::filesystem::remove(database.string() + "-shm");
        std::cout << "PASS: goal attention, utility-weighted strategy valuation, revision adaptation, inactive-goal control and persistence\n";
        return 0;
    } catch (const std::exception& error) {
        std::filesystem::remove(database);
        std::filesystem::remove(database.string() + "-wal");
        std::filesystem::remove(database.string() + "-shm");
        std::cerr << "FAIL: " << error.what() << '\n';
        return 1;
    }
}
