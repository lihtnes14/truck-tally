import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { createMicRecorder } from "./audio";

export default function App() {
  const [sessions, setSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [language, setLanguage] = useState("ta-IN");
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Tap Start Recording to speak a trip.");
  const [lastTranscript, setLastTranscript] = useState("");
  const [customerInput, setCustomerInput] = useState("");
  const recorderRef = useRef(null);

  async function refreshSessions(selectId = null) {
    const { sessions: list } = await api.listSessions();
    setSessions(list);
    const targetId = selectId || (activeSession && activeSession.id) || (list[0] && list[0].id);
    if (targetId) {
      const { session } = await api.getSession(targetId);
      setActiveSession(session);
      setCustomerInput(session.customer_name || "");
    } else {
      const { session } = await api.createSession("Walk-in / Cash");
      setActiveSession(session);
      setCustomerInput(session.customer_name || "");
      const { sessions: updated } = await api.listSessions();
      setSessions(updated);
    }
  }

  useEffect(() => {
    refreshSessions();
  }, []);

  async function handleNewSession() {
    const { session } = await api.createSession("Walk-in / Cash");
    setLastTranscript("");
    setStatus("Started a new bill session.");
    setDrawerOpen(false);
    await refreshSessions(session.id);
  }

  async function handleSelectSession(id) {
    setDrawerOpen(false);
    setLastTranscript("");
    const { session } = await api.getSession(id);
    setActiveSession(session);
    setCustomerInput(session.customer_name || "");
  }

  async function handleDeleteSession(e, id) {
    e.stopPropagation();
    await api.deleteSession(id);
    const nextId = activeSession?.id === id ? null : activeSession?.id;
    setActiveSession(null);
    await refreshSessions(nextId);
  }

  async function handleToggleRecord() {
    if (!activeSession) return;
    if (!recording) {
      try {
        recorderRef.current = createMicRecorder();
        await recorderRef.current.start();
        setRecording(true);
        setStatus("Listening... Tap Stop & Add Entry when finished.");
      } catch (err) {
        setStatus(`Mic error: ${err.message}`);
      }
    } else {
      setRecording(false);
      setBusy(true);
      setStatus("Transcribing with Google STT & extracting fields...");
      try {
        const wavBlob = await recorderRef.current.stop();
        const res = await api.uploadVoice(activeSession.id, wavBlob, language);
        setLastTranscript(res.transcript || "(No speech recognized)");
        setActiveSession(res.session);
        const { sessions: list } = await api.listSessions();
        setSessions(list);
        if (res.llm_error) {
          setStatus(`LLM error: ${res.llm_error}`);
        } else {
          setStatus("Entry added to bill.");
        }
      } catch (err) {
        setStatus(`Error: ${err.message}`);
      } finally {
        setBusy(false);
      }
    }
  }

  async function handleCustomerBlur() {
    if (!activeSession) return;
    const trimmed = customerInput.trim() || "Walk-in / Cash";
    if (trimmed === activeSession.customer_name) return;
    const { session } = await api.updateSession(activeSession.id, {
      customer_name: trimmed,
      title: `${trimmed} (${activeSession.bill_number})`,
    });
    setActiveSession(session);
    const { sessions: list } = await api.listSessions();
    setSessions(list);
  }

  async function handleEntryChange(entryId, field, value) {
    if (!activeSession) return;
    const { session } = await api.updateEntry(activeSession.id, entryId, { [field]: value });
    setActiveSession(session);
    const { sessions: list } = await api.listSessions();
    setSessions(list);
  }

  async function handleAddBlankRow() {
    if (!activeSession) return;
    const { session } = await api.addEntry(activeSession.id, {});
    setActiveSession(session);
    const { sessions: list } = await api.listSessions();
    setSessions(list);
  }

  async function handleDeleteEntry(entryId) {
    if (!activeSession) return;
    const { session } = await api.deleteEntry(activeSession.id, entryId);
    setActiveSession(session);
    const { sessions: list } = await api.listSessions();
    setSessions(list);
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left">
          <button className="icon-btn" onClick={() => setDrawerOpen(true)} aria-label="Open sessions">
            ☰
          </button>
          <div>
            <div className="brand-title">PA Transport</div>
            <div className="brand-sub">{activeSession ? activeSession.bill_number : "Loading..."}</div>
          </div>
        </div>
        <button className="new-btn" onClick={handleNewSession}>
          + New Bill
        </button>
      </header>

      <main className="main-content">
        <section className="card">
          <div className="row">
            <input
              className="inp"
              value={customerInput}
              onChange={(e) => setCustomerInput(e.target.value)}
              onBlur={handleCustomerBlur}
              placeholder="Bill To (Customer Name)"
            />
            <select
              className="sel"
              style={{ maxWidth: 145 }}
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              disabled={recording || busy}
            >
              <option value="ta-IN">Tamil (ta-IN)</option>
              <option value="en-IN">English (en-IN)</option>
              <option value="en-US">English (en-US)</option>
            </select>
          </div>

          <button
            className={`mic-btn ${recording ? "recording" : "idle"}`}
            onClick={handleToggleRecord}
            disabled={busy || !activeSession}
          >
            {recording ? "Stop & Add Entry" : busy ? "Processing..." : "Start Recording"}
          </button>

          <div className="status-text">{status}</div>
          {lastTranscript && <div className="transcript-box">{lastTranscript}</div>}
        </section>

        <section className="card">
          <div className="section-hdr">
            <span className="section-title">
              Bill Entries ({activeSession?.entries?.length || 0})
            </span>
            <button className="small-btn" onClick={handleAddBlankRow}>
              + Add Row
            </button>
          </div>

          {!activeSession?.entries?.length ? (
            <div className="status-text">No entries in this session yet.</div>
          ) : (
            activeSession.entries.map((entry, idx) => (
              <div className="entry-card" key={entry.id}>
                <div className="entry-top">
                  <span>#{idx + 1}</span>
                  <button className="del-btn" onClick={() => handleDeleteEntry(entry.id)}>
                    Remove
                  </button>
                </div>
                <div className="entry-grid">
                  <input
                    className="inp"
                    defaultValue={entry.date || ""}
                    placeholder="DD-MM-YYYY"
                    onBlur={(e) => handleEntryChange(entry.id, "date", e.target.value)}
                  />
                  <input
                    className="inp"
                    defaultValue={entry.dc_number || ""}
                    placeholder="DC No."
                    onBlur={(e) => handleEntryChange(entry.id, "dc_number", e.target.value)}
                  />
                  <input
                    className="inp full"
                    defaultValue={entry.route || ""}
                    placeholder="From → Checkpoint → To"
                    onBlur={(e) => handleEntryChange(entry.id, "route", e.target.value)}
                  />
                  <input
                    className="inp full"
                    type="number"
                    step="0.01"
                    defaultValue={entry.price ?? ""}
                    placeholder="Price (INR)"
                    onBlur={(e) => handleEntryChange(entry.id, "price", e.target.value)}
                  />
                </div>
              </div>
            ))
          )}
        </section>
      </main>

      {activeSession && (
        <footer className="bottom-bar">
          <div>
            <div className="total-label">Total Amount (INR)</div>
            <div className="total-val">₹{Number(activeSession.total || 0).toFixed(2)}</div>
          </div>
          <button
            className="paper-btn"
            onClick={() => window.open(api.paperUrl(activeSession.id), "_blank")}
          >
            Paper Invoice
          </button>
        </footer>
      )}

      {drawerOpen && (
        <div className="drawer-backdrop" onClick={() => setDrawerOpen(false)}>
          <aside className="drawer" onClick={(e) => e.stopPropagation()}>
            <div className="section-hdr" style={{ marginBottom: 0 }}>
              <span className="section-title">Bill Sessions</span>
              <button className="small-btn" onClick={() => setDrawerOpen(false)}>
                Close
              </button>
            </div>
            <button className="new-btn" onClick={handleNewSession}>
              + New Bill Session
            </button>
            <div className="session-list">
              {sessions.map((s) => (
                <div
                  key={s.id}
                  className={`session-item ${s.id === activeSession?.id ? "active" : ""}`}
                  onClick={() => handleSelectSession(s.id)}
                >
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>{s.title}</div>
                    <div style={{ fontSize: 11, color: "#94a3b8" }}>
                      {s.created_at} • {s.entry_count} items • ₹{Number(s.total || 0).toFixed(2)}
                    </div>
                  </div>
                  <button className="del-btn" onClick={(e) => handleDeleteSession(e, s.id)}>
                    ×
                  </button>
                </div>
              ))}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
