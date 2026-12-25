"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { CandidateProfile, Resume } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

export function ResumeManagerView({ onProfileUpdated }: { onProfileUpdated?: () => void }) {
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [roleTag, setRoleTag] = useState("general_fresher");
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest<{ results?: Resume[] } | Resume[]>("/resumes/");
      setResumes(Array.isArray(res) ? res : res.results || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleUpload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fileInput = form.querySelector("input[type='file']") as HTMLInputElement;
    const file = fileInput?.files?.[0];
    if (!file) {
      setMessage("Please choose a PDF, DOCX, or TXT file.");
      return;
    }
    setUploading(true);
    setMessage("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("role_tag", roleTag);
      if (title.trim()) fd.append("title", title.trim());
      fd.append("preserve_verified", "true");
      fd.append("trigger_discovery", "true");

      const res = await apiRequest<{ discovery_status: string; resume: Resume }>("/resumes/upload/", {
        method: "POST",
        body: fd,
      });
      setMessage(
        `Uploaded and parsed "${res.resume.original_filename}". Verified fields preserved. Job discovery status: ${res.discovery_status}.`
      );
      setTitle("");
      form.reset();
      await load();
      onProfileUpdated?.();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSetDefault(id: string) {
    await apiRequest(`/resumes/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ is_default: true }),
    });
    await load();
  }

  async function handleTailor(id: string, targetTag: string) {
    setMessage("");
    try {
      await apiRequest(`/resumes/${id}/tailor/`, {
        method: "POST",
        body: JSON.stringify({ role_tag: targetTag }),
      });
      setMessage(`Generated factually verified tailored resume version for ${targetTag.replace(/_/g, " ")}.`);
      await load();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not generate tailored version.");
    }
  }

  async function handleDelete(id: string) {
    await apiRequest(`/resumes/${id}/`, { method: "DELETE" });
    await load();
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Resume Manager</h1>
        <p className="text-sm text-slate-500">
          Upload PDF, DOCX, or TXT resumes. Uploading automatically extracts your profile and starts job discovery while preserving previously verified fields.
        </p>
      </div>

      <form onSubmit={handleUpload} className="card space-y-4 p-5">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-500">Resume File (PDF/DOCX/TXT)</label>
            <input type="file" accept=".pdf,.docx,.txt" className="input" required />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-500">Title (optional)</label>
            <input
              className="input"
              placeholder="e.g. Backend Python Resume"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-500">Target Profile Tag</label>
            <select className="input" value={roleTag} onChange={(e) => setRoleTag(e.target.value)}>
              <option value="general_fresher">General Fresher</option>
              <option value="software_developer">Software Developer</option>
              <option value="backend_developer">Backend Developer</option>
              <option value="frontend_developer">Frontend Developer</option>
              <option value="fullstack_developer">Full-Stack Developer</option>
              <option value="devops">DevOps Engineer</option>
              <option value="cloud_engineer">Cloud Engineer</option>
              <option value="ai_engineer">AI / ML Engineer</option>
            </select>
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" disabled={uploading} className="btn-accent">
            {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            {uploading ? "Extracting Profile & Starting Search..." : "Upload Resume & Start Discovery"}
          </button>
        </div>
      </form>

      {message && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-sm text-blue-800 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-200">
          {message}
        </div>
      )}

      {loading ? (
        <div className="card flex justify-center py-10">
          <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
        </div>
      ) : resumes.length === 0 ? (
        <div className="card p-10 text-center text-sm text-slate-500">
          No resumes uploaded yet. Upload your first resume above to unlock profile intelligence and one-click applications.
        </div>
      ) : (
        <div className="space-y-3">
          {resumes.map((r) => (
            <div key={r.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="flex items-start gap-3">
                  <div className="rounded-lg bg-slate-100 p-2.5 dark:bg-slate-800">
                    <FileText className="h-5 w-5 text-slate-600 dark:text-slate-300" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-semibold">{r.title}</h3>
                      {r.is_default && <StatusBadge value="verified" label="Default" />}
                      <StatusBadge value="ready_to_apply" label={r.role_tag.replace(/_/g, " ")} />
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {r.original_filename} · {r.file_format.toUpperCase()} ·{" "}
                      {(r.file_size_bytes / 1024).toFixed(1)} KB
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {!r.is_default && (
                    <button onClick={() => handleSetDefault(r.id)} className="btn-secondary px-2.5 py-1.5 text-xs">
                      Set Default
                    </button>
                  )}
                  <button
                    onClick={() => handleTailor(r.id, r.role_tag)}
                    className="btn-secondary px-2.5 py-1.5 text-xs"
                  >
                    <Wand2 className="h-3.5 w-3.5" /> Create Tailored DOCX
                  </button>
                  <a href={r.download_url} className="btn-secondary px-2.5 py-1.5 text-xs">
                    <Download className="h-3.5 w-3.5" /> Download
                  </a>
                  <button
                    onClick={() => handleDelete(r.id)}
                    className="rounded-lg border border-slate-200 p-1.5 text-slate-400 hover:text-rose-600 dark:border-slate-700"
                    title="Delete"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {r.versions && r.versions.length > 0 && (
                <div className="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800">
                  <p className="mb-2 text-xs font-medium text-slate-500">Tailored Versions (Original preserved separately)</p>
                  <div className="space-y-1.5">
                    {r.versions.map((v) => (
                      <div
                        key={v.id}
                        className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/40"
                      >
                        <span>
                          {v.version_name}{" "}
                          <span className="text-emerald-600">(Factual integrity verified)</span>
                        </span>
                        {v.download_url && (
                          <a href={v.download_url} className="text-blue-600 hover:underline">
                            Download DOCX
                          </a>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const PROFILE_FIELDS: Array<[keyof CandidateProfile, string]> = [
  ["full_name", "Full Name"],
  ["email", "Email"],
  ["phone", "Phone"],
  ["location", "Location"],
  ["college_university", "College / University"],
  ["degree", "Degree"],
  ["branch", "Branch / Specialization"],
  ["graduation_year", "Graduation Year"],
  ["cgpa_or_percentage", "CGPA / Percentage"],
  ["summary", "Professional Summary"],
];

export function CandidateProfileView() {
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [newSkill, setNewSkill] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const p = await apiRequest<CandidateProfile>("/candidates/profile/");
      setProfile(p);
      const d: Record<string, string> = {};
      for (const [k] of PROFILE_FIELDS) {
        d[k] = p[k] !== null && p[k] !== undefined ? String(p[k]) : "";
      }
      setDraft(d);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function saveField(fieldKey: string) {
    setSaving(true);
    setMessage("");
    try {
      const val = fieldKey === "graduation_year" ? (draft[fieldKey] ? Number(draft[fieldKey]) : null) : draft[fieldKey];
      const updated = await apiRequest<CandidateProfile>("/candidates/profile/", {
        method: "PATCH",
        body: JSON.stringify({ [fieldKey]: val }),
      });
      setProfile(updated);
      setMessage(`Saved & verified "${fieldKey.replace(/_/g, " ")}". It will be preserved across future resume replacements.`);
    } finally {
      setSaving(false);
    }
  }

  async function verifyField(fieldKey: string) {
    const updated = await apiRequest<CandidateProfile>("/candidates/profile/", {
      method: "PATCH",
      body: JSON.stringify({ verify_fields: [fieldKey] }),
    });
    setProfile(updated);
  }

  async function addSkill(e: React.FormEvent) {
    e.preventDefault();
    if (!newSkill.trim()) return;
    await apiRequest("/candidates/skills/", {
      method: "POST",
      body: JSON.stringify({ name: newSkill.trim(), proficiency: "listed" }),
    });
    setNewSkill("");
    await load();
  }

  async function removeSkill(id: string) {
    await apiRequest(`/candidates/skills/${id}/`, { method: "DELETE" });
    await load();
  }

  if (loading || !profile) {
    return (
      <div className="card flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Candidate Profile</h1>
          <p className="text-sm text-slate-500">
            Extracted strictly from your resume with field-level provenance, confidence, and verification status.
          </p>
        </div>
        <button onClick={load} className="btn-secondary">
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
          {message}
        </div>
      )}

      <div className="card p-5">
        <h2 className="mb-4 text-sm font-semibold">Core Profile Fields</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {PROFILE_FIELDS.map(([key, label]) => {
            const meta = profile.field_metadata?.[key];
            return (
              <div key={key} className={key === "summary" ? "md:col-span-2" : ""}>
                <div className="mb-1 flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-600 dark:text-slate-300">{label}</span>
                  <div className="flex items-center gap-1.5">
                    {meta && (
                      <>
                        <span className="text-[11px] text-slate-400">
                          {Math.round((meta.confidence || 0) * 100)}% · {meta.source}
                        </span>
                        <StatusBadge value={meta.verification_status} />
                      </>
                    )}
                  </div>
                </div>
                <div className="flex gap-2">
                  {key === "summary" ? (
                    <textarea
                      className="input min-h-[76px]"
                      value={draft[key] || ""}
                      onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
                    />
                  ) : (
                    <input
                      className="input"
                      value={draft[key] || ""}
                      onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
                    />
                  )}
                  <button
                    onClick={() => saveField(key)}
                    disabled={saving}
                    className="btn-secondary shrink-0 px-2.5 text-xs"
                  >
                    Save
                  </button>
                  {meta && meta.verification_status === "unverified" && (
                    <button
                      onClick={() => verifyField(key)}
                      className="btn-secondary shrink-0 px-2 text-xs text-emerald-600"
                      title="Mark Verified"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Skills */}
      <div className="card p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold">Technical Skills ({profile.skills.length})</h2>
            <p className="text-xs text-slate-500">
              Skills mentioned only in projects are marked honestly as &quot;mentioned in project&quot;.
            </p>
          </div>
          <form onSubmit={addSkill} className="flex gap-2">
            <input
              className="input w-48 py-1.5 text-xs"
              placeholder="Add skill (e.g. Docker)"
              value={newSkill}
              onChange={(e) => setNewSkill(e.target.value)}
            />
            <button type="submit" className="btn-primary py-1.5 text-xs">
              <Plus className="h-3.5 w-3.5" /> Add
            </button>
          </form>
        </div>
        <div className="flex flex-wrap gap-2">
          {profile.skills.map((s) => (
            <span
              key={s.id}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
            >
              <span className="font-medium">{s.canonical_name}</span>
              <span className="text-[10px] text-slate-400">
                {s.proficiency === "mentioned_in_project" ? "project" : s.category}
              </span>
              <button onClick={() => removeSkill(s.id)} className="text-slate-400 hover:text-rose-500">
                ×
              </button>
            </span>
          ))}
        </div>
      </div>

      {/* Projects vs Experience kept strictly separate */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <div className="card p-5">
          <h2 className="mb-3 text-sm font-semibold">Projects ({profile.projects.length})</h2>
          {profile.projects.length === 0 ? (
            <p className="text-xs text-slate-500">No projects extracted yet.</p>
          ) : (
            <div className="space-y-3">
              {profile.projects.map((p) => (
                <div key={p.id} className="rounded-lg border border-slate-100 p-3 text-xs dark:border-slate-800">
                  <div className="font-semibold">{p.title}</div>
                  {p.description && <p className="mt-1 text-slate-500">{p.description}</p>}
                  {p.technologies.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {p.technologies.map((t) => (
                        <span key={t} className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">
                          {t}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              Experience & Internships ({profile.experiences.length})
            </h2>
            <span className="text-xs font-medium text-slate-500">
              Total: {profile.total_experience_years} yrs
            </span>
          </div>
          {profile.experiences.length === 0 ? (
            <p className="text-xs text-slate-500">
              No employment or internship history extracted (projects are never converted into employment).
            </p>
          ) : (
            <div className="space-y-3">
              {profile.experiences.map((exp) => (
                <div key={exp.id} className="rounded-lg border border-slate-100 p-3 text-xs dark:border-slate-800">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">
                      {exp.title} — {exp.company}
                    </span>
                    <StatusBadge value="ready_to_apply" label={exp.experience_type} />
                  </div>
                  {exp.description && <p className="mt-1 text-slate-500">{exp.description}</p>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
