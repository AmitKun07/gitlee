"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { useUpdateDeveloperProfile } from "@/hooks/mutations/profile-mutations";
import { formatApiError } from "@/lib/api/errors";
import {
  COMMON_TIMEZONES,
  profileEditSchema,
  type ProfileEditFormValues,
} from "@/lib/profile/validation";
import type { DeveloperProfile } from "@/types/api/profile";

interface ProfileEditFormProps {
  profile: DeveloperProfile;
}

export function ProfileEditForm({ profile }: ProfileEditFormProps) {
  const [feedback, setFeedback] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const updateMutation = useUpdateDeveloperProfile();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<ProfileEditFormValues>({
    resolver: zodResolver(profileEditSchema),
    defaultValues: {
      display_name: profile.display_name,
      timezone: profile.timezone,
      bio: profile.bio ?? "",
    },
  });

  useEffect(() => {
    reset({
      display_name: profile.display_name,
      timezone: profile.timezone,
      bio: profile.bio ?? "",
    });
  }, [profile.bio, profile.display_name, profile.timezone, reset]);

  const onSubmit = async (values: ProfileEditFormValues) => {
    setFeedback(null);
    try {
      const updated = await updateMutation.mutateAsync({
        slug: profile.slug,
        data: {
          display_name: values.display_name,
          timezone: values.timezone,
          bio: values.bio?.trim() ? values.bio.trim() : null,
        },
      });
      const tzChanged = values.timezone !== profile.timezone;
      setFeedback({
        kind: "ok",
        text: tzChanged
          ? `Profile updated. Daily activity recalculated for ${updated.timezone}.`
          : "Profile details saved.",
      });
    } catch (err) {
      setFeedback({ kind: "error", text: formatApiError(err) });
    }
  };

  return (
    <section className="card" style={{ marginTop: 16 }} aria-labelledby="profile-edit-heading">
      <h3 id="profile-edit-heading">Profile settings</h3>
      <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
        Updating timezone recalculates LeetCode submission dates and unified daily records cleanly on
        the backend.
      </p>

      {feedback && (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={`alert-banner ${feedback.kind === "error" ? "alert-error" : ""}`}
          style={{ marginTop: 12 }}
        >
          {feedback.text}
        </div>
      )}

      <form
        onSubmit={handleSubmit(onSubmit)}
        style={{ display: "grid", gap: 14, marginTop: 14, maxWidth: 640 }}
        noValidate
      >
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <label>
            <span>Display name</span>
            <input {...register("display_name")} placeholder="Amit Kumar" />
            {errors.display_name && (
              <small style={{ color: "var(--status-error)" }}>{errors.display_name.message}</small>
            )}
          </label>

          <label>
            <span>Timezone (IANA)</span>
            <input
              {...register("timezone")}
              list="gitlee-common-timezones"
              placeholder="Asia/Kolkata"
            />
            <datalist id="gitlee-common-timezones">
              {COMMON_TIMEZONES.map((tz) => (
                <option key={tz} value={tz} />
              ))}
            </datalist>
            {errors.timezone && (
              <small style={{ color: "var(--status-error)" }}>{errors.timezone.message}</small>
            )}
          </label>
        </div>

        <label>
          <span>Bio</span>
          <input {...register("bio")} placeholder="Short developer bio (optional)" />
          {errors.bio && (
            <small style={{ color: "var(--status-error)" }}>{errors.bio.message}</small>
          )}
        </label>

        <div>
          <button type="submit" disabled={updateMutation.isPending || !isDirty}>
            {updateMutation.isPending ? "Saving changes…" : "Save profile"}
          </button>
        </div>
      </form>
    </section>
  );
}
