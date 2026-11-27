import type { MetadataRoute } from "next";

import { SITE_URL } from "@/site";

export default function sitemap(): MetadataRoute.Sitemap {
  const lastModified = new Date();

  return [
    { url: `${SITE_URL}/`, lastModified, changeFrequency: "weekly", priority: 1 },
    { url: `${SITE_URL}/wifi`, lastModified, changeFrequency: "monthly", priority: 0.7 },
    { url: `${SITE_URL}/shorts/wifi`, lastModified, changeFrequency: "monthly", priority: 0.7 },
    { url: `${SITE_URL}/saci`, lastModified, changeFrequency: "monthly", priority: 0.7 },
    { url: `${SITE_URL}/kwid`, lastModified, changeFrequency: "monthly", priority: 0.7 },
  ];
}
