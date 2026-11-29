export const SESSION_COOKIE = "session";

export type Role = "student" | "admin";

export interface Session {
  email: string;
  role: Role;
}

export const ROLE_LABELS: Record<Role, string> = {
  student: "Étudiant",
  admin: "Administrateur",
};

export function isRole(value: unknown): value is Role {
  return value === "student" || value === "admin";
}

export function displayName(email: string): string {
  const localPart = email.split("@")[0] ?? "";
  return localPart
    .replace(/[._]/g, " ")
    .split(" ")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function initials(name: string): string {
  const letters = name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join("");
  return letters || "?";
}