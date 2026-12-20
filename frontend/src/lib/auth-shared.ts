import type { components } from "@/lib/api-schema";

export const SESSION_COOKIE = "emsi_session";

export type Role = components["schemas"]["UserRole"];
export type DisplayRole = Role | "super_admin";

export interface Session {
  email: string;
  role: Role;
  isSuperAdmin: boolean;
  name?: string | null;
  firstName?: string | null;
  mustChangePassword: boolean;
}

export const ROLE_LABELS: Record<DisplayRole, string> = {
  student: "Étudiant",
  admin: "Administrateur",
  super_admin: "Super administrateur",
};

export function displayRole(role: Role, isSuperAdmin: boolean): DisplayRole {
  return isSuperAdmin ? "super_admin" : role;
}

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
    "Créer des comptes étudiants et envoyer leurs identifiants",
    "Gérer les accès et les comptes étudiants",
  ],
};

export const SUPER_ADMIN_PERMISSIONS = [
  ...ROLE_PERMISSIONS.admin,
  "Créer et gérer les comptes administrateurs",
  "Attribuer les rôles Étudiant et Administrateur",
];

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
