"use server";

import { redirect } from "next/navigation";

import { isRole, type Role } from "@/lib/auth-shared";
import { endSession, startSession } from "@/lib/session";

const DEV_ACCOUNTS: Record<Role, string> = {
  student: "etudiant@emsi-edu.ma",
  admin: "admin@emsi-edu.ma",
};

export async function loginAsDev(role: Role): Promise<void> {
  if (process.env.DEV_LOGIN !== "true" || !isRole(role)) {
    throw new Error("Connexion de test indisponible.");
  }
  await startSession({ email: DEV_ACCOUNTS[role], role });
  redirect("/chat");
}

export async function logout(): Promise<void> {
  await endSession();
  redirect("/login");
}