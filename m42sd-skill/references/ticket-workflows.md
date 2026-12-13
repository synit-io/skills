# Closing

Close only after the requester confirms resolution or explicitly requests
closure. Ask every question in `behavior.close_questions` and how many
additional working-time minutes to record (`0` only when all work is already
tracked; maximum 1440). Work time is booked to the token identity, not to the
human operator.

Immediately before closing, build one plain-text solution summary from the
journal and pass it as `close-ticket --comment`. It is sent as `Comments` of
the close request and stored in the internal close journal entry
(`VisibleInPortal=0`); do not create a separate portal-visible summary. With
`--notify-initiator` the server mails the initiator and the comment may reach
the requester, so use it only when the human asked for it and the text is
written for the requester. `--kb <GUID>` links a KB article from `search-kb`.

The CLI validates the reason, records and verifies the time, then closes. If
anything fails after the time was recorded, the failure JSON carries
`work_time_entry`, `work_time_recorded: true`, and a `retry_hint`: inspect the
ticket and retry with `--work-minutes 0`; never book the time again.

Pre-close states, processed entries, state-close fallback, and automatic
responsible-person assignment follow reviewed `behavior`. A `journal_warning`
or `auto_recipient_warning` in any mutation output means the state changed but
a side effect needs manual repair.

## Typical flows

If the ticket changed during confirmation, review the changes with the human
before using a new timestamp. Never refresh a timestamp just to bypass a mismatch.

```text
New request:      resolve-user -> create-ticket -> return ticket_number and portal_url
Ticket status:    get-ticket -> summarize state, latest relevant entry, open questions
Work or handover: refresh get-ticket and pass its timestamp before each write
Closing:          get-ticket -> close questions -> solution summary -> refresh get-ticket
                  -> close-ticket --reason <r> --comment <summary> --work-minutes <m>
                     --expected-timestamp <ts> --confirm
Reopening:        get-ticket -> human confirms -> refresh get-ticket -> reopen-ticket --comment <why>
                     --expected-timestamp <ts> --confirm
```
