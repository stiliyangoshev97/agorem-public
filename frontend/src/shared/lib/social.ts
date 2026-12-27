/** @fileoverview Footer social links. The URLs come from the operator-managed site config
 * (GET /api/site/config -> social), set at runtime from /admin (no rebuild). A platform appears in the
 * footer only when its URL is set, so an unset one simply does not render (no dead links). */

export type SocialPlatform = 'facebook' | 'x' | 'linkedin';

export interface SocialLink {
  platform: SocialPlatform;
  url: string;
  /** i18n key for the accessible name (icon-only links need one). */
  labelKey: string;
}

export interface SocialConfig {
  facebook?: string | null;
  x?: string | null;
  linkedin?: string | null;
}

const PLATFORMS: { platform: SocialPlatform; labelKey: string }[] = [
  { platform: 'facebook', labelKey: 'footer.social.facebook' },
  { platform: 'x', labelKey: 'footer.social.x' },
  { platform: 'linkedin', labelKey: 'footer.social.linkedin' },
];

/** Build the rendered list from the operator-set config, dropping any unset link (no dead icons). */
export function socialLinksFrom(social: SocialConfig | null | undefined): SocialLink[] {
  if (!social) return [];
  return PLATFORMS.flatMap(({ platform, labelKey }) => {
    const url = social[platform];
    return typeof url === 'string' && url.trim()
      ? [{ platform, url: url.trim(), labelKey }]
      : [];
  });
}
