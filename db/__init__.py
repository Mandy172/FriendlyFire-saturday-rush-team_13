"""SQLite storage for customer enquiries and customer memory, shared by the chat page and the owner page.

Split into modules (connection, schema, phones, enquiries, customers); every name stays importable as db.X.
db.DB_PATH is read on every connect, so setting it (tests, PAWNA_DB_PATH, scripts) switches the database file.
db.store defines a small storage interface (Store) and the SQLite implementation, for a hosted database later."""
from db.connection import (  # noqa: F401
    BUSY_TIMEOUT_SECONDS,
    DB_PATH,
    _now,
    connect,
    transaction,
)
from db.customers import (  # noqa: F401
    get_customer,
    get_tone_pref,
    list_customers,
    set_tone_pref,
    upsert_customer,
)
from db.enquiries import (  # noqa: F401
    _append_note,
    _places,
    approve_cancellation,
    assign_enquiry,
    confirm_by_owner,
    find_open_enquiry,
    get_held,
    insert_enquiry,
    keep_booking,
    list_enquiries,
    mark_done,
    open_counts_by_assignee,
    people_of,
    release,
    request_owner_action,
    set_bot_reply,
    set_people,
    slot_availability,
    update_enquiry,
)
from db.phones import (  # noqa: F401
    mask_phone,
    normalize_phone,
    phone_error,
    valid_phone,
)
from db.schema import (  # noqa: F401
    ASSIGNEES,
    CLOSED_STATUSES,
    CUSTOMERS_SCHEMA,
    REQUEST_KINDS,
    SCHEMA,
    STATUS_CHECK,
    STATUSES,
    TONE_PREFS,
    _migrate_customers,
    _migrate_enquiries,
    init_db,
)

