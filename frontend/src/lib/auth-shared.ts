import type { components } from "@/lib/api-schema";

export const SESSION_COOKIE = "emsi_session";

export type Role = components["schemas"]["UserRole"];

export interface Session {
  email: string;
  role: Role;
  name?: string | null;
  firstName?: string | null;
}

export const ROLE_LABELS: Record<Role, string> = {
  student: "Étudiant",
  admin: "Administrateur",
};

export const ROLE_PERMISSIONS: Record<Role, string[]> = {
  student: [
    "Poser des questions à l’assistant",
    "Consulter les sources des réponses",
    "Retrouver et supprimer tes conversations",
  ],
  admin: [
    "Poser des questions à l’assistant",
    "Consulter les sources des réponses",
    "Retrouver et supprimer tes conversations",
    "Importer et gérer les documents du corpus",
    "Suivre l’état d’indexation des documents",
    "Inviter des étudiants et des administrateurs",
    "Donner le rôle administrateur à un compte existant",
  ],
};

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
