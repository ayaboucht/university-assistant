"use client";

import { useSyncExternalStore } from "react";

export type TextSize = "normal" | "large";

export interface Settings {
  textSize: TextSize;
  streamAnswers: boolean;
  openSources: boolean;
}

export const DEFAULT_SETTINGS: Settings = {
  textSize: "normal",
  streamAnswers: true,
  openSources: false,
};

const STORAGE_KEY = "emsi-assistant-settings";
const listeners = new Set<() => void>();

let lastRaw: string | null = null;
let lastValue: Settings = DEFAULT_SETTINGS;

function parse(raw: string | null): Settings {
  if (!raw) {
    return DEFAULT_SETTINGS;
  }
  try {
    const data = JSON.parse(raw) as Partial<Settings>;
    return {
      textSize: data.textSize === "large" ? "large" : "normal",
      streamAnswers: data.streamAnswers !== false,
      openSources: data.openSources === true,
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function getSettings(): Settings {
  if (typeof window === "undefined") {
    return DEFAULT_SETTINGS;
  }
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    raw = null;
  }
  if (raw !== lastRaw) {
    lastRaw = raw;
    lastValue = parse(raw);
  }
  return lastValue;
}

export function updateSettings(changes: Partial<Settings>): void {
  const next = { ...getSettings(), ...changes };
  const serialized = JSON.stringify(next);
  try {
    window.localStorage.setItem(STORAGE_KEY, serialized);
  } catch {
    // Stockage indisponible : les réglages restent valables jusqu’au rechargement.
  }
  lastRaw = serialized;
  lastValue = next;
  listeners.forEach((listener) => listener());
}

function subscribe(callback: () => void): () => void {
  listeners.add(callback);
  window.addEventListener("storage", callback);
  return () => {
    listeners.delete(callback);
    window.removeEventListener("storage", callback);
  };
}

export function useSettings(): Settings {
  return useSyncExternalStore(subscribe, getSettings, () => DEFAULT_SETTINGS);
}
