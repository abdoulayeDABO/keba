import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Keba — Assistant juridique",
    short_name: "Keba",
    description:
      "Un assistant juridique calme et précis. Des réponses sourcées, en français.",
    start_url: "/",
    display: "standalone",
    background_color: "#FAFAFA",
    theme_color: "#C2410C",
    lang: "fr",
    icons: [
      {
        src: "/images/keba-icon.svg",
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
      {
        src: "/images/keba-icon-192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/images/keba-icon-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any",
      },
    ],
  };
}
