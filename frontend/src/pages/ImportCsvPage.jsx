import { useRef, useState } from "react";

import { api, ApiError } from "../api.js";
import { Banner, Icon, StatCard } from "../components/ui.jsx";
import { shiftISO, todayISO, yesterdayISO } from "../utils.js";

const TEMPLATE_HEADER =
  "sale_date,item_name,category,unit,qty_prepared,qty_sold,qty_wasted,stockout_flag,notes";

function buildTemplate() {
  const d1 = shiftISO(todayISO(), -2);
  const d2 = yesterdayISO();
  return (
    [
      TEMPLATE_HEADER,
      `${d1},Masala Dosa,breakfast,plate,60,52,,false,normal day`,
      `${d2},Masala Chai,beverage,cup,150,150,0,true,sold out by 5pm`,
      `${d2},Samosa,snack,piece,90,72,18,false,`,
      `${d2},Veg Fried Rice,lunch,plate,,40,,false,only sold count known`,
    ].join("\n") + "\n"
  );
}

function downloadTemplate() {
  const blob = new Blob([buildTemplate()], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "daily_sales_template.csv";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export default function ImportCsvPage() {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  function handleFile(candidate) {
    setError("");
    setResult(null);
    if (!candidate) return;
    if (!candidate.name.toLowerCase().endsWith(".csv")) {
      setFile(null);
      setError(`"${candidate.name}" is not a .csv file. Only .csv files are accepted.`);
      return;
    }
    setFile(candidate);
  }

  async function upload() {
    if (!file || uploading) return;
    setUploading(true);
    setError("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api("/sales/import", { method: "POST", formData });
      setResult(res);
      setFile(null);
    } catch (e) {
      setResult(null);
      setError(e instanceof ApiError ? e.message : e.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div>
      {error ? <Banner tone="danger">{error}</Banner> : null}

      <div className="import-grid">
        <div className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">Upload sales CSV</h2>
              <p className="card-sub">
                The whole file is checked first for required columns; then each row is validated
                and saved on its own.
              </p>
            </div>
            <button type="button" className="btn btn-ghost btn-sm" onClick={downloadTemplate}>
              <Icon name="download" size={14} />
              Download template
            </button>
          </div>
          <div className="card-body">
            <div
              className={`dropzone${dragging ? " drag" : ""}`}
              role="button"
              tabIndex={0}
              onClick={() => inputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  inputRef.current?.click();
                }
              }}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                handleFile(e.dataTransfer.files?.[0]);
              }}
            >
              <div className="dropzone-icon">
                <Icon name="upload" size={22} />
              </div>
              <strong>{file ? file.name : "Drop your CSV here, or click to browse"}</strong>
              <span>
                {file
                  ? `${(file.size / 1024).toFixed(1)} KB — ready to upload`
                  : "UTF-8 .csv up to 5 MB and 5,000 rows"}
              </span>
              <input
                ref={inputRef}
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  handleFile(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </div>

            <div className="import-actions">
              <button
                type="button"
                className="btn btn-primary"
                onClick={upload}
                disabled={!file || uploading}
              >
                {uploading ? <span className="spinner" aria-hidden="true" /> : <Icon name="upload" size={16} />}
                {uploading ? "Uploading…" : "Upload and import"}
              </button>
              {file ? (
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => setFile(null)}
                  disabled={uploading}
                >
                  Clear
                </button>
              ) : null}
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">What the CSV should look like</h2>
              <p className="card-sub">Header row required. Column order does not matter.</p>
            </div>
          </div>
          <div className="card-body">
            <div className="table-wrap" style={{ marginBottom: 16 }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Column</th>
                    <th>Required</th>
                    <th>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>
                      <code>sale_date</code>
                    </td>
                    <td>
                      <span className="badge badge-red">Yes</span>
                    </td>
                    <td>YYYY-MM-DD, not in the future</td>
                  </tr>
                  <tr>
                    <td>
                      <code>item_name</code>
                    </td>
                    <td>
                      <span className="badge badge-red">Yes</span>
                    </td>
                    <td>Must match a menu item (case-insensitive)</td>
                  </tr>
                  <tr>
                    <td>
                      <code>qty_sold</code>
                    </td>
                    <td>
                      <span className="badge badge-red">Yes</span>
                    </td>
                    <td>Whole number ≥ 0</td>
                  </tr>
                  <tr>
                    <td>
                      <code>qty_prepared</code>
                    </td>
                    <td>
                      <span className="badge badge-gray">Optional</span>
                    </td>
                    <td>Whole number; wasted is derived from it</td>
                  </tr>
                  <tr>
                    <td>
                      <code>qty_wasted</code>
                    </td>
                    <td>
                      <span className="badge badge-gray">Optional</span>
                    </td>
                    <td>If given with prepared: sold + wasted = prepared</td>
                  </tr>
                  <tr>
                    <td>
                      <code>stockout_flag</code>
                    </td>
                    <td>
                      <span className="badge badge-gray">Optional</span>
                    </td>
                    <td>true/false; if blank, true when sold ≥ prepared</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <ul className="rule-list">
              <li>
                Extra columns like <code>category</code>, <code>unit</code> and <code>notes</code>{" "}
                are ignored — safe to keep them in your export.
              </li>
              <li>
                Bad rows are reported with their row number and skipped; the valid rows in the same
                file are still saved.
              </li>
              <li>
                Re-uploading an item on a date that already exists updates it instead of creating a
                duplicate. Duplicate item + date rows inside one file are rejected.
              </li>
              <li>
                A file with a missing required column, wrong encoding or no rows fails as a whole
                and is logged for audit.
              </li>
            </ul>
          </div>
        </div>
      </div>

      {result ? (
        <>
          <div className="stat-grid">
            <StatCard label="Rows inserted" value={result.inserted_rows} tone="good" />
            <StatCard label="Rows updated" value={result.updated_rows} />
            <StatCard
              label="Rows failed"
              value={result.failed_rows}
              tone={result.failed_rows > 0 ? "bad" : undefined}
            />
            <StatCard
              label="Total data rows"
              value={result.total_rows}
              sub={`Batch #${result.batch_id} · ${result.filename} · ${result.status}`}
            />
          </div>

          {result.failed_rows === 0 ? (
            <Banner tone="success">
              <strong>Import complete.</strong> All {result.total_rows} row(s) from{" "}
              {result.filename} were saved. Existing entries for the same item and date were
              updated in place.
            </Banner>
          ) : (
            <div className="card">
              <div className="card-head">
                <div>
                  <h2 className="card-title">Rows that need fixing ({result.failed_rows})</h2>
                  <p className="card-sub">
                    {result.inserted_rows + result.updated_rows} valid row(s) from{" "}
                    {result.filename} were saved. Fix these lines and upload the file again.
                  </p>
                </div>
              </div>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 90 }}>Row</th>
                      <th>Problem</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.errors.map((rowError, index) => (
                      <tr key={`${rowError.row}-${index}`}>
                        <td className="mono">{rowError.row}</td>
                        <td>{rowError.error}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="card-foot">
                Row numbers refer to the line in the uploaded file, counting the header as row 1.
              </div>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
