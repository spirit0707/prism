BEAT_SCHEDULE = {
    "fetch-all-sources": {
        "task": "app.workers.tasks.fetch.auto_fetch_tick",
        "schedule": 60.0,
    },
    "refresh-rubric-embeddings": {
        "task": "app.workers.tasks.embed.refresh_rubric_embeddings",
        "schedule": 3600.0,
    },
    "janitor-stuck-labeling": {
        "task": "app.workers.tasks.label.janitor_stuck_labeling",
        "schedule": 600.0,
    },
}
