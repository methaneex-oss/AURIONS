#include "aurions/task_run_store.hpp"
#include <sqlite3.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <random>
#include <stdexcept>
#include <string_view>
namespace aurions { namespace {
using Id=std::array<unsigned char,16>;
std::int64_t now(){return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count();}
Id make_id(){std::random_device r;Id b{};for(auto& x:b)x=static_cast<unsigned char>(r()&255U);b[6]=static_cast<unsigned char>((b[6]&15U)|64U);b[8]=static_cast<unsigned char>((b[8]&63U)|128U);return b;}
std::string fmt(const Id& b){constexpr char h[]="0123456789abcdef";std::string s;s.reserve(36);for(std::size_t i=0;i<16;++i){if(i==4||i==6||i==8||i==10)s+='-';s+=h[(b[i]>>4U)&15U];s+=h[b[i]&15U];}return s;}
Id parse(std::string_view s){if(s.size()!=36)throw std::invalid_argument("task-run ID must be UUID");Id b{};std::size_t n=0;auto hex=[](char c)->unsigned char{if(c>='0'&&c<='9')return static_cast<unsigned char>(c-'0');if(c>='a'&&c<='f')return static_cast<unsigned char>(c-'a'+10);if(c>='A'&&c<='F')return static_cast<unsigned char>(c-'A'+10);throw std::invalid_argument("task-run ID non-hex");};for(std::size_t i=0;i<s.size();){if(i==8||i==13||i==18||i==23){if(s[i]!='-')throw std::invalid_argument("task-run ID malformed");++i;continue;}if(n>=16||i+1>=s.size())throw std::invalid_argument("task-run ID malformed");b[n++]=static_cast<unsigned char>((hex(s[i])<<4U)|hex(s[i+1]));i+=2;}if(n!=16)throw std::invalid_argument("task-run ID malformed");return b;}
void check(int rc,sqlite3* d,std::string_view op){if(rc!=SQLITE_OK&&rc!=SQLITE_DONE&&rc!=SQLITE_ROW)throw std::runtime_error(std::string(op)+": "+sqlite3_errmsg(d));}
class St{public:St(sqlite3*d,const char*q){check(sqlite3_prepare_v2(d,q,-1,&s,nullptr),d,"prepare");}~St(){sqlite3_finalize(s);}St(const St&)=delete;sqlite3_stmt* get()const{return s;}private:sqlite3_stmt*s{};};
void bid(sqlite3*d,sqlite3_stmt*s,int i,const Id&b){check(sqlite3_bind_blob(s,i,b.data(),16,SQLITE_TRANSIENT),d,"bind id");}
void bt(sqlite3*d,sqlite3_stmt*s,int i,const std::string&v){check(sqlite3_bind_text(s,i,v.data(),static_cast<int>(v.size()),SQLITE_TRANSIENT),d,"bind text");}
void bo(sqlite3*d,sqlite3_stmt*s,int i,const std::optional<std::string>&v){if(v)bt(d,s,i,*v);else check(sqlite3_bind_null(s,i),d,"bind NULL");}
std::string ct(sqlite3_stmt*s,int i){const auto*p=sqlite3_column_text(s,i);int n=sqlite3_column_bytes(s,i);return p?std::string(reinterpret_cast<const char*>(p),static_cast<std::size_t>(n)):std::string{};}
std::string ci(sqlite3_stmt*s,int i){const auto*p=static_cast<const unsigned char*>(sqlite3_column_blob(s,i));if(!p||sqlite3_column_bytes(s,i)!=16)throw std::runtime_error("stored UUID malformed");Id b{};std::copy(p,p+16,b.begin());return fmt(b);}
std::optional<std::string> co(sqlite3_stmt*s,int i){return sqlite3_column_type(s,i)==SQLITE_NULL?std::nullopt:std::optional<std::string>(ct(s,i));}
void exec(sqlite3*d,const char*q){char*e=nullptr;int rc=sqlite3_exec(d,q,nullptr,nullptr,&e);if(rc!=SQLITE_OK){std::string m=e?e:sqlite3_errmsg(d);sqlite3_free(e);throw std::runtime_error("SQLite execution: "+m);}}
class Tx{public:explicit Tx(sqlite3*d):db(d){exec(db,"BEGIN IMMEDIATE");}~Tx(){if(!done)sqlite3_exec(db,"ROLLBACK",nullptr,nullptr,nullptr);}void commit(){exec(db,"COMMIT");done=true;}private:sqlite3*db{};bool done{};};
bool valid(std::string_view s){return s=="queued"||s=="running"||s=="paused"||s=="completed"||s=="failed"||s=="cancelled"||s=="blocked"||s=="lost";}
bool terminal(std::string_view s){return s=="completed"||s=="failed"||s=="cancelled";}
bool allowed(std::string_view a,std::string_view b){if(a=="queued")return b=="running"||b=="cancelled"||b=="blocked"||b=="lost";if(a=="running")return b=="paused"||b=="completed"||b=="failed"||b=="cancelled"||b=="blocked"||b=="lost";if(a=="paused")return b=="running"||b=="cancelled"||b=="blocked"||b=="lost";if(a=="blocked")return b=="running"||b=="failed"||b=="cancelled"||b=="lost";if(a=="lost")return b=="running"||b=="blocked"||b=="failed"||b=="cancelled";return false;}
TaskRun read_run(sqlite3_stmt*s){return TaskRun{ci(s,0),ct(s,1),ct(s,2),sqlite3_column_int64(s,3),sqlite3_column_double(s,4),ct(s,5),ct(s,6),sqlite3_column_int64(s,7),sqlite3_column_int64(s,8),co(s,9)};}
TaskRunTransition read_event(sqlite3_stmt*s){return TaskRunTransition{ci(s,0),ci(s,1),co(s,2),ct(s,3),sqlite3_column_int64(s,4),sqlite3_column_int64(s,5),ct(s,6),ct(s,7),ct(s,8),co(s,9),co(s,10),co(s,11),sqlite3_column_int64(s,12)};}
} // namespace
TaskRunStore::TaskRunStore(const std::filesystem::path&p){auto parent=p.parent_path();if(!parent.empty())std::filesystem::create_directories(parent);int rc=sqlite3_open_v2(p.string().c_str(),&db_,SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE|SQLITE_OPEN_FULLMUTEX,nullptr);if(rc!=SQLITE_OK){std::string m=db_?sqlite3_errmsg(db_):"no SQLite handle";if(db_)sqlite3_close(db_);db_=nullptr;throw std::runtime_error("cannot open task-run DB: "+m);}try{exec(db_,"PRAGMA foreign_keys=ON");check(sqlite3_busy_timeout(db_,5000),db_,"busy timeout");Tx schema_tx(db_);{St version(db_,"PRAGMA user_version");check(sqlite3_step(version.get()),db_,"read schema version");int current=sqlite3_column_int(version.get(),0);if(current>1)throw std::runtime_error("task-run schema version newer than supported");}exec(db_,R"sql(
CREATE TABLE IF NOT EXISTS task_runs(task_run_id BLOB PRIMARY KEY CHECK(length(task_run_id)=16),task_definition_ref TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN('queued','running','paused','completed','failed','cancelled','blocked','lost')),revision INTEGER NOT NULL CHECK(revision>=1),priority REAL NOT NULL,budget_json TEXT NOT NULL CHECK(json_valid(budget_json) AND json_type(budget_json)='object'),checkpoint_refs_json TEXT NOT NULL CHECK(json_valid(checkpoint_refs_json) AND json_type(checkpoint_refs_json)='array'),created_at_ms INTEGER NOT NULL,updated_at_ms INTEGER NOT NULL,failure_ref TEXT) STRICT;
CREATE TABLE IF NOT EXISTS task_run_transitions(event_id BLOB PRIMARY KEY CHECK(length(event_id)=16),task_run_id BLOB NOT NULL REFERENCES task_runs(task_run_id),from_state TEXT,to_state TEXT NOT NULL,previous_revision INTEGER NOT NULL CHECK(previous_revision>=0),revision INTEGER NOT NULL CHECK(revision>=1),cause_type TEXT NOT NULL,cause_ref TEXT NOT NULL,actor_ref TEXT NOT NULL,checkpoint_ref TEXT,failure_ref TEXT,reconciliation_ref TEXT,occurred_at_ms INTEGER NOT NULL,UNIQUE(task_run_id,revision)) STRICT;
CREATE INDEX IF NOT EXISTS idx_task_run_transitions_order ON task_run_transitions(task_run_id,revision);
CREATE TRIGGER IF NOT EXISTS task_run_transitions_no_update
BEFORE UPDATE ON task_run_transitions
BEGIN
    SELECT RAISE(ABORT,'task-run transition history is immutable');
END;
CREATE TRIGGER IF NOT EXISTS task_run_transitions_no_delete
BEFORE DELETE ON task_run_transitions
BEGIN
    SELECT RAISE(ABORT,'task-run transition history is immutable');
END;
CREATE TRIGGER IF NOT EXISTS task_runs_update_requires_transition
BEFORE UPDATE OF state,revision ON task_runs
WHEN NOT EXISTS (
    SELECT 1 FROM task_run_transitions
    WHERE task_run_id=OLD.task_run_id
      AND from_state=OLD.state
      AND to_state=NEW.state
      AND previous_revision=OLD.revision
      AND revision=NEW.revision
)
BEGIN
    SELECT RAISE(ABORT,'task-run state update requires a matching transition event');
END;
CREATE TRIGGER IF NOT EXISTS task_runs_no_delete
BEFORE DELETE ON task_runs
BEGIN
    SELECT RAISE(ABORT,'task-run records are immutable and cannot be deleted');
END;
)sql");exec(db_,"PRAGMA user_version=1");schema_tx.commit();}catch(...){sqlite3_close(db_);db_=nullptr;throw;}}
TaskRunStore::~TaskRunStore(){if(db_)sqlite3_close(db_);}
TaskRun TaskRunStore::create(const std::string&def,double priority,const std::string&budget,const std::string&cause,const std::string&actor){if(def.empty()||cause.empty()||actor.empty())throw std::invalid_argument("task definition, cause, actor required");if(!std::isfinite(priority))throw std::invalid_argument("priority must be finite");if(budget.empty()||budget.size()>8192)throw std::invalid_argument("budget JSON size invalid");auto id=make_id(),ev=make_id();auto t=now();Tx tx(db_);{St q(db_,"INSERT INTO task_runs(task_run_id,task_definition_ref,state,revision,priority,budget_json,checkpoint_refs_json,created_at_ms,updated_at_ms,failure_ref)VALUES(?1,?2,'queued',1,?3,?4,'[]',?5,?5,NULL)");bid(db_,q.get(),1,id);bt(db_,q.get(),2,def);check(sqlite3_bind_double(q.get(),3,priority),db_,"priority");bt(db_,q.get(),4,budget);check(sqlite3_bind_int64(q.get(),5,t),db_,"created");check(sqlite3_step(q.get()),db_,"create run");}{St q(db_,"INSERT INTO task_run_transitions(event_id,task_run_id,from_state,to_state,previous_revision,revision,cause_type,cause_ref,actor_ref,occurred_at_ms)VALUES(?1,?2,NULL,'queued',0,1,'created',?3,?4,?5)");bid(db_,q.get(),1,ev);bid(db_,q.get(),2,id);bt(db_,q.get(),3,cause);bt(db_,q.get(),4,actor);check(sqlite3_bind_int64(q.get(),5,t),db_,"event time");check(sqlite3_step(q.get()),db_,"creation event");}tx.commit();return TaskRun{fmt(id),def,"queued",1,priority,budget,"[]",t,t,std::nullopt};}
TaskRun TaskRunStore::transition(const std::string&str_id,std::int64_t expected,const std::string&target,const std::string&type,const std::string&cause,const std::string&actor,std::optional<std::string>checkpoint,std::optional<std::string>failure,std::optional<std::string>reconciliation){auto id=parse(str_id);if(expected<1)throw std::invalid_argument("expected revision positive");if(!valid(target))throw std::invalid_argument("target state invalid");if(type.empty()||cause.empty()||actor.empty())throw std::invalid_argument("transition cause/actor required");if(checkpoint&&checkpoint->empty())checkpoint.reset();if(failure&&failure->empty())failure.reset();if(reconciliation&&reconciliation->empty())reconciliation.reset();Tx tx(db_);TaskRun cur;{St q(db_,"SELECT task_run_id,task_definition_ref,state,revision,priority,budget_json,checkpoint_refs_json,created_at_ms,updated_at_ms,failure_ref FROM task_runs WHERE task_run_id=?1");bid(db_,q.get(),1,id);int rc=sqlite3_step(q.get());if(rc==SQLITE_DONE)throw std::runtime_error("task run not found");check(rc,db_,"read task run");cur=read_run(q.get());}if(cur.revision!=expected)throw std::runtime_error("task-run revision conflict");if(terminal(cur.state))throw std::runtime_error("terminal task-run state cannot transition");if(cur.state==target)throw std::invalid_argument("task-run no-op transition");if(!allowed(cur.state,target))throw std::invalid_argument("task-run transition not permitted");if((target=="failed"||target=="blocked")&&!failure)throw std::invalid_argument("failed/blocked requires failure_ref");if(failure&&target!="failed"&&target!="blocked")throw std::invalid_argument("failure_ref only valid for failed/blocked");if(cur.state=="lost"&&!reconciliation)throw std::invalid_argument("lost run requires reconciliation_ref");if(reconciliation&&cur.state!="lost")throw std::invalid_argument("reconciliation_ref only valid for lost run");auto ev=make_id();auto t=now();{St q(db_,"INSERT INTO task_run_transitions(event_id,task_run_id,from_state,to_state,previous_revision,revision,cause_type,cause_ref,actor_ref,checkpoint_ref,failure_ref,reconciliation_ref,occurred_at_ms)VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13)");bid(db_,q.get(),1,ev);bid(db_,q.get(),2,id);bt(db_,q.get(),3,cur.state);bt(db_,q.get(),4,target);check(sqlite3_bind_int64(q.get(),5,cur.revision),db_,"prev revision");check(sqlite3_bind_int64(q.get(),6,cur.revision+1),db_,"next revision");bt(db_,q.get(),7,type);bt(db_,q.get(),8,cause);bt(db_,q.get(),9,actor);bo(db_,q.get(),10,checkpoint);bo(db_,q.get(),11,failure);bo(db_,q.get(),12,reconciliation);check(sqlite3_bind_int64(q.get(),13,t),db_,"event time");check(sqlite3_step(q.get()),db_,"append transition");}{St q(db_,R"sql(UPDATE task_runs SET state=?1,revision=?2,updated_at_ms=?3,checkpoint_refs_json=CASE WHEN ?4 IS NULL THEN checkpoint_refs_json ELSE json_insert(checkpoint_refs_json,'$[#]',?4) END,failure_ref=CASE WHEN ?5 IS NOT NULL THEN ?5 WHEN ?1 IN ('running','queued','paused','completed','cancelled','lost') THEN NULL ELSE failure_ref END WHERE task_run_id=?6 AND revision=?7)sql");bt(db_,q.get(),1,target);check(sqlite3_bind_int64(q.get(),2,cur.revision+1),db_,"new revision");check(sqlite3_bind_int64(q.get(),3,t),db_,"updated time");bo(db_,q.get(),4,checkpoint);bo(db_,q.get(),5,failure);bid(db_,q.get(),6,id);check(sqlite3_bind_int64(q.get(),7,cur.revision),db_,"expected revision");check(sqlite3_step(q.get()),db_,"update run");if(sqlite3_changes(db_)!=1)throw std::runtime_error("task-run revision conflict");}tx.commit();cur.state=target;cur.revision++;cur.updated_at_ms=t;if(target!="failed"&&target!="blocked")cur.failure_ref.reset();if(failure)cur.failure_ref=failure;if(checkpoint){St q(db_,"SELECT checkpoint_refs_json FROM task_runs WHERE task_run_id=?1");bid(db_,q.get(),1,id);check(sqlite3_step(q.get()),db_,"read checkpoints");cur.checkpoint_refs_json=ct(q.get(),0);}return cur;}
std::optional<TaskRun> TaskRunStore::get(const std::string&str_id)const{auto id=parse(str_id);St q(db_,"SELECT task_run_id,task_definition_ref,state,revision,priority,budget_json,checkpoint_refs_json,created_at_ms,updated_at_ms,failure_ref FROM task_runs WHERE task_run_id=?1");bid(db_,q.get(),1,id);int rc=sqlite3_step(q.get());if(rc==SQLITE_DONE)return std::nullopt;check(rc,db_,"get run");return read_run(q.get());}
std::vector<TaskRunTransition> TaskRunStore::transitions(const std::string&str_id)const{auto id=parse(str_id);St q(db_,"SELECT event_id,task_run_id,from_state,to_state,previous_revision,revision,cause_type,cause_ref,actor_ref,checkpoint_ref,failure_ref,reconciliation_ref,occurred_at_ms FROM task_run_transitions WHERE task_run_id=?1 ORDER BY revision");bid(db_,q.get(),1,id);std::vector<TaskRunTransition> out;for(;;){int rc=sqlite3_step(q.get());if(rc==SQLITE_DONE)break;check(rc,db_,"read events");out.push_back(read_event(q.get()));}return out;}
} // namespace aurions
