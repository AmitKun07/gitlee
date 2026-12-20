import { z } from "zod";

export const SLUG_REGEX = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export function isValidIanaTimezone(value: string): boolean {
  const cleaned = value.trim();
  if (!cleaned) return false;
  try {
    Intl.DateTimeFormat(undefined, { timeZone: cleaned });
    return true;
  } catch {
    return false;
  }
}

export const COMMON_TIMEZONES = [
  "UTC",
  "Asia/Kolkata",
  "America/New_York",
  "America/Los_Angeles",
  "America/Chicago",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Tokyo",
  "Asia/Singapore",
  "Australia/Sydney",
] as const;

export const profileEditSchema = z.object({
  display_name: z
    .string()
    .trim()
    .min(1, "Display name is required.")
    .max(150, "Display name must be 150 characters or fewer."),
  timezone: z
    .string()
    .trim()
    .min(1, "Timezone is required.")
    .max(64, "Timezone must be 64 characters or fewer.")
    .refine(isValidIanaTimezone, "Must be a valid IANA timezone (e.g., UTC, Asia/Kolkata)."),
  bio: z
    .string()
    .max(2000, "Bio must be 2000 characters or fewer.")
    .optional()
    .or(z.literal("")),
});

export type ProfileEditFormValues = z.infer<typeof profileEditSchema>;

export const providerUsernameSchema = z.object({
  username: z
    .string()
    .trim()
    .min(1, "Username is required.")
    .max(100, "Username must be 100 characters or fewer.")
    .refine((val) => !/\s/.test(val), "Username cannot contain spaces."),
});

export type ProviderUsernameFormValues = z.infer<typeof providerUsernameSchema>;
