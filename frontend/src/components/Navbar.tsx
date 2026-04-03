"use client";

import Link from "next/link";
import { useAuth } from "@/lib/auth";

export default function Navbar() {
  const { email, logout } = useAuth();

  return (
    <nav className="bg-heading text-white px-6 py-3 flex items-center justify-between">
      <Link href="/dashboard" className="text-lg font-bold tracking-wide">
        CFForecast
      </Link>
      {email && (
        <div className="flex items-center gap-4 text-sm">
          <span className="text-gray-300">{email}</span>
          <button
            onClick={logout}
            className="text-accent hover:text-white transition-colors"
          >
            Sign out
          </button>
        </div>
      )}
    </nav>
  );
}
