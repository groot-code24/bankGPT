"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

export default function Nav() {
  const path = usePathname();
  const links = [
    { href: "/",       label: "Console" },
    { href: "/audit",  label: "Audit" },
    { href: "/evals",  label: "Evals" },
  ];
  return (
    <header className="topbar">
      <div className="brand">
        bank<span className="tick">gpt</span>
        <span className="brand-chevron">▸</span>
      </div>
      <nav className="nav">
        {links.map((l) => (
          <Link key={l.href} href={l.href} className={path === l.href ? "active" : ""}>
            {l.label}
          </Link>
        ))}
      </nav>
      <span className="live-dot">sandbox · user-001</span>
    </header>
  );
}
