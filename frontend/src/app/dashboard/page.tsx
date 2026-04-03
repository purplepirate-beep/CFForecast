"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Navbar from "@/components/Navbar";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import type { Upload } from "@/lib/types";

export default function DashboardPage() {
  const { email, isLoading } = useAuth();
  const router = useRouter();
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!isLoading && !email) router.replace("/login");
  }, [isLoading, email, router]);

  const loadUploads = useCallback(async () => {
    try {
      const data = await api.get<Upload[]>("/api/v1/uploads");
      setUploads(data);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (email) loadUploads();
  }, [email, loadUploads]);

  async function handleUpload(file: File) {
    setError("");
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const upload = await api.post<Upload>("/api/v1/uploads", form);
      setUploads((prev) => [upload, ...prev]);
      router.push(`/prepare/${upload.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files[0];
    if (file) handleUpload(file);
  }

  async function handleDelete(id: number) {
    try {
      await api.delete(`/api/v1/uploads/${id}`);
      setUploads((prev) => prev.filter((u) => u.id !== id));
    } catch {
      // ignore
    }
  }

  function statusBadge(status: string) {
    const colors: Record<string, string> = {
      pending: "bg-gray-200 text-gray-700",
      parsed: "bg-blue-100 text-blue-700",
      analyzed: "bg-accent/20 text-amber-800",
      forecast_ready: "bg-green-100 text-green-700",
      error: "bg-red-100 text-red-700",
    };
    return (
      <span
        className={`px-2 py-0.5 rounded text-xs font-medium ${colors[status] || colors.pending}`}
      >
        {status}
      </span>
    );
  }

  function getLink(upload: Upload) {
    if (upload.status === "forecast_ready" || upload.status === "analyzed") {
      return `/forecast/${upload.id}`;
    }
    return `/prepare/${upload.id}`;
  }

  if (isLoading) return null;

  return (
    <div className="flex-1 flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-4xl mx-auto w-full px-6 py-8">
        <h1 className="text-2xl font-bold mb-6">Dashboard</h1>

        {/* Upload zone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors mb-8 ${
            dragOver
              ? "border-primary bg-primary/5"
              : "border-gray-300 hover:border-primary"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".xlsx,.xls"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) handleUpload(file);
            }}
          />
          {uploading ? (
            <p className="text-muted">Uploading and parsing...</p>
          ) : (
            <>
              <p className="text-lg font-medium text-heading">
                Drop your GL Excel file here
              </p>
              <p className="text-sm text-muted mt-1">or click to browse</p>
            </>
          )}
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-50 text-red-700 text-sm rounded">
            {error}
          </div>
        )}

        {/* Uploads list */}
        {uploads.length > 0 && (
          <div className="border rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b">
                <tr>
                  <th className="text-left px-4 py-3 font-medium text-muted">
                    File
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-muted">
                    Status
                  </th>
                  <th className="text-left px-4 py-3 font-medium text-muted">
                    Uploaded
                  </th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {uploads.map((u) => (
                  <tr key={u.id} className="border-b last:border-b-0">
                    <td className="px-4 py-3">
                      <button
                        onClick={() => router.push(getLink(u))}
                        className="text-primary hover:underline font-medium"
                      >
                        {u.filename}
                      </button>
                    </td>
                    <td className="px-4 py-3">{statusBadge(u.status)}</td>
                    <td className="px-4 py-3 text-muted">
                      {new Date(u.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => handleDelete(u.id)}
                        className="text-red-500 hover:text-red-700 text-xs"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  );
}
