# Scout: architecture

The same on one printed page: [architecture.pdf](architecture.pdf).

Scout is one agent with a fixed set of steps. **AI** reads and writes language, **code** controls what happens next and records it, and a **person** approves and decides.

```mermaid
flowchart TB
    subgraph S1["1. Set up the job"]
        direction LR
        J["Manager adds job"]:::person --> D["Draft rules and questions, flag unfair ones"]:::ai --> AP["Manager approves"]:::person --> AD["Draft advert and outreach"]:::ai --> OK["Manager approves"]:::person
    end
    subgraph S2["2. Source and screen"]
        direction LR
        CV["CVs: apply link or upload"]:::code --> H["Hide personal details: AI finds them, code removes them"]:::ai --> S["Judge each rule, with a quote"]:::ai --> Q["Check quotes, group, count the score"]:::code
    end
    subgraph S3["3. Interview"]
        direction LR
        IV["Manager invites"]:::person --> C["Same main questions, plus follow-ups"]:::ai --> U["Update results, flag conflicts"]:::ai --> SU["Suggest: offer, check first or no"]:::code
    end
    subgraph S4["4. Decide and offer"]
        direction LR
        DEC["Manager: yes or no, with reason"]:::person --> O["Fill the offer or rejection template"]:::code --> SEND["Person sends it"]:::person
        ASK["Ask why: answers from the record"]:::ai
    end
    subgraph TECH["Runs on: Oracle VM (ARM), Docker. Every step is saved."]
        direction LR
        CA["Existing Caddy: HTTPS"] -->|edge network| APP["FastAPI: React, API, worker, checks"]
        APP --> PG[("Postgres: data, waiting work, audit record")]
        APP --> FS[("Disk: CV files")]
        APP --> LLM["DeepSeek on Together, via Hugging Face"]
    end
    S1 --> S2 --> S3 --> S4 --> TECH
    classDef ai fill:#dbeafe,stroke:#1d4ed8,color:#000
    classDef person fill:#fef3c7,stroke:#b45309,color:#000
    classDef code fill:#e5e7eb,stroke:#374151,color:#000
```

Blue = AI, yellow = person, grey = code.

## One CV, upload to decision

Saved and marked *waiting* → worker picks it up → code extracts the text (or asks the manager to paste it) → personal details hidden → AI judges each rule → code verifies each quote, else *unclear* → results saved with rule version and model → grouped and scored by code → interview → code suggests offer, check first or no → manager decides → code fills the letter template, with only what the manager typed → manager approves and sends it.

## Restarts and 30 CVs

A background worker in the app checks a few CVs at a time. **No Redis: the waiting list is a status in Postgres.** After a restart, unfinished checks go back to *waiting*, so a few AI calls may repeat. A failed check is shown to the manager to retry; one cut off 3 times is too. This assumes one app process.

## Why

| Choice | Reason |
|---|---|
| Fixed steps, not a free-roaming agent | Every decision can be explained and audited |
| FastAPI, React, Postgres | Known well; one backend, no microservices |
| Docker on the existing VM | Free and always on; its Caddy gets one site file, other apps are untouched |

## Access and limits

**There is no login in v0:** anyone with the site types a name, which is recorded but not verified, and can see everything uploaded. A real version needs proper accounts. Each candidate has a private chat link; Postgres is not on the shared network. CV text goes to an outside model provider: once to find name, address, age and gender (emails, phones and links already removed by code), then again with those hidden, to judge it. So one AI call does read the name, and the one that judges does not. Hiding details reduces bias but does not remove it. One server, no backups in v0.
