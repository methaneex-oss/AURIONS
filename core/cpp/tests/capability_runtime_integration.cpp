#include "aurions/belief_store.hpp"
#include "aurions/capability_runtime.hpp"
#include "aurions/experience_store.hpp"
#include "aurions/representation_store.hpp"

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

}  // namespace

int main() {
    const auto database = std::filesystem::temp_directory_path() /
        ("aurions-capability-runtime-" + std::to_string(
            std::filesystem::file_time_type::clock::now().time_since_epoch().count()) + ".sqlite3");
    std::filesystem::remove(database);
    try {
        std::string invocation_id;
        std::string public_experience_id;
        std::string representation_id;
        std::string belief_id;
        int belief_revision{};
        {
            aurions::ExperienceStore experiences(database);
            aurions::RepresentationStore representations(database);
            aurions::BeliefStore beliefs(database);
            const auto public_experience = experiences.record(
                "observation", "public archive evidence", "fixture:public", 0);
            const auto private_experience = experiences.record(
                "observation", "private archive evidence", "fixture:private", 1);
            const auto representation = representations.record(
                public_experience.id, "semantic_tag",
                "{\"kind\":\"archive\",\"label\":\"public\"}",
                "integration_fixture", "{\"uncertainty\":\"fixture\"}");
            auto belief = beliefs.create("archive", "public archive marker", 0.5);
            belief = beliefs.add_evidence(belief.id, public_experience.id, "supports", 0.95, 1.0);
            auto private_belief = beliefs.create("archive", "private archive marker", 0.5);
            private_belief = beliefs.add_evidence(
                private_belief.id, private_experience.id, "supports", 0.95, 1.0);
            public_experience_id = public_experience.id;
            representation_id = representation.id;
            belief_id = belief.id;
            belief_revision = belief.revisions.back().number;

            {
                aurions::CapabilityRuntimeStore runtime(database);
                const auto discovered = runtime.discover("search archive", 0);
                require(discovered.size() == 1, "public memory capability should be discovered");
                require(runtime.discover("search archive", 1).empty(),
                        "public-only capability must not be discovered for private context");

                require_throws([&] {
                    (void)runtime.begin_invocation(
                        "capability:memory.search", "owner:local", "prediction:fixture",
                        "{\"query\":\"archive\"}",
                        "[\"experience:00000000-0000-4000-8000-000000000000\"]", 0);
                }, "unknown request evidence reference must be rejected");

                require_throws([&] {
                    (void)runtime.begin_invocation(
                        "capability:memory.search", "owner:local", "prediction:fixture",
                        "{\"query\":\"archive\"}", "[]", 1);
                }, "private invocation must be rejected");

                invocation_id = runtime.begin_invocation(
                    "capability:memory.search", "owner:local", "prediction:fixture",
                    "{\"query\":\"archive\"}",
                    "[\"experience:" + public_experience.id + "\"]", 0);

                const std::string result_json =
                    "{\"schema_version\":\"aurions.memory-search-result.v1\",\"content\":\"public archive evidence\"}";
                require_throws([&] {
                    runtime.complete_invocation(
                        invocation_id, result_json,
                        "[\"experience:" + private_experience.id + "\"]");
                }, "private result evidence reference must be rejected");
                require_throws([&] {
                    runtime.complete_invocation(
                        invocation_id, result_json,
                        "[\"belief:" + private_belief.id + ":" +
                        std::to_string(private_belief.revisions.back().number) + "\"]");
                }, "belief with private evidence must be rejected");
                require_throws([&] {
                    runtime.complete_invocation(
                        invocation_id, result_json,
                        "[\"experience:00000000-0000-4000-8000-000000000000\"]");
                }, "nonexistent result evidence reference must be rejected");

                const std::string refs =
                    "[\"experience:" + public_experience.id +
                    "\",\"representation:" + representation.id +
                    "\",\"belief:" + belief.id + ":" +
                    std::to_string(belief_revision) + "\"]";
                runtime.complete_invocation(invocation_id, result_json, refs);
                const auto completed = runtime.get_invocation(invocation_id);
                require(completed.has_value(), "completed invocation must be readable");
                require(completed->status == "completed", "invocation must reach completed state");
                require(completed->result_evidence_refs_json == refs,
                        "validated result references must be persisted exactly");
            }
            // Re-open the runtime after the writer process scope ends. The
            // invocation and evidence receipt must survive the store restart.
            {
                aurions::CapabilityRuntimeStore restarted(database);
                const auto persisted = restarted.get_invocation(invocation_id);
                require(persisted.has_value(), "invocation must survive runtime-store restart");
                require(persisted->status == "completed", "restart must preserve completed state");
                require(persisted->result_evidence_refs_json.find(public_experience_id) != std::string::npos,
                        "restart must preserve provenance references");
                require(persisted->result_evidence_refs_json.find(representation_id) != std::string::npos,
                        "restart must preserve representation provenance");
                require(persisted->result_evidence_refs_json.find(belief_id) != std::string::npos,
                        "restart must preserve belief provenance");
            }
        }
        std::filesystem::remove(database);
        std::filesystem::remove(database.string() + "-wal");
        std::filesystem::remove(database.string() + "-shm");
        std::cout << "PASS: capability invocation validates active public evidence, rejects private/stale/unknown references, and persists verified receipts across restart\n";
        return 0;
    } catch (const std::exception& error) {
        std::filesystem::remove(database);
        std::filesystem::remove(database.string() + "-wal");
        std::filesystem::remove(database.string() + "-shm");
        std::cerr << "FAIL: " << error.what() << '\n';
        return 1;
    }
}
