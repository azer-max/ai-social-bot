const APP_NAME = "AI Social Studio";
const OPERATOR = "Nesr Elbarya Office (مكتب نسر البرية), operated via codi911.com";
const SITE = "https://aistudio.codi911.com";
const CONTACT = "+20 103 393 3544 / +20 122 038 1472";
const UPDATED = "October 8, 2026";

export const terms = {
  title: "Terms of Service",
  updated: UPDATED,
  intro: `These Terms of Service govern your use of ${APP_NAME} (${SITE}), a private content tool operated by ${OPERATOR}. By using the service you agree to these terms.`,
  sections: [
    {
      heading: "1. What the service does",
      body: [
        `${APP_NAME} lets authorized team members upload product photos (directly or through our Telegram bot), enhance them with AI, generate short vertical videos with captions and music, and publish that content to social media accounts they own, such as TikTok and Facebook Pages.`,
      ],
    },
    {
      heading: "2. Accounts and access",
      body: [
        "Access is limited to accounts created by the operator. You are responsible for keeping your login credentials confidential and for all activity under your account.",
        "When you connect a TikTok or Facebook account, you authorize the service to act on that account only for the actions you request, such as uploading and publishing videos or photos.",
      ],
    },
    {
      heading: "3. Your content",
      body: [
        "You keep all rights to the photos, videos and text you upload. You confirm that you own or have permission to use that content, including any people, brands or music shown in it.",
        "You grant the service a limited license to store, process and transform your content solely to provide the features you use.",
      ],
    },
    {
      heading: "4. Acceptable use",
      body: [
        "You must not use the service to publish illegal, misleading, hateful or infringing content, or content that violates the terms and community guidelines of TikTok, Facebook or any other connected platform.",
        "You must not attempt to access other users' data, disrupt the service, or reverse engineer it.",
      ],
    },
    {
      heading: "5. Third-party platforms",
      body: [
        "Publishing depends on third-party services (TikTok, Meta/Facebook, Google Gemini, Telegram). Their terms also apply to your use of them. We are not responsible for their availability, decisions, or changes to their APIs.",
        "A post is only reported as published when the platform confirms it.",
      ],
    },
    {
      heading: "6. AI-generated output",
      body: [
        "AI-enhanced images, captions and hashtags may contain mistakes. Review all content before publishing. You are responsible for what you publish.",
      ],
    },
    {
      heading: "7. Disconnecting and termination",
      body: [
        "You can disconnect a social account at any time from the Social Accounts page or from the platform's own settings. We may suspend access that violates these terms.",
      ],
    },
    {
      heading: "8. Disclaimer and liability",
      body: [
        "The service is provided \"as is\" without warranties of any kind. To the extent permitted by law, the operator is not liable for indirect or consequential damages, lost profits, or content removed by third-party platforms.",
      ],
    },
    {
      heading: "9. Changes",
      body: ["We may update these terms. The date above shows the latest version. Continued use means you accept the updated terms."],
    },
    {
      heading: "10. Contact",
      body: [`Questions about these terms: ${CONTACT}, or through ${SITE}.`],
    },
  ],
};

export const privacy = {
  title: "Privacy Policy",
  updated: UPDATED,
  intro: `This Privacy Policy explains what information ${APP_NAME} (${SITE}), operated by ${OPERATOR}, collects, how it is used, and the choices you have.`,
  sections: [
    {
      heading: "1. Information we collect",
      body: [
        "Account information: the email address and a securely hashed password for dashboard users.",
        "Content you provide: photos, videos, captions and messages you send through the dashboard or our Telegram bot, and your Telegram user ID and chat ID so the bot can reply to you.",
        "Connected social accounts: when you connect TikTok or Facebook, we receive the access tokens and basic profile information the platform shares (for TikTok: open ID, display name and avatar via user.info.basic and user.info.profile; for Facebook: the Pages you manage and their access tokens).",
        "Technical logs: request logs, error logs and publishing results needed to run and secure the service.",
      ],
    },
    {
      heading: "2. How we use information",
      body: [
        "To process your photos, generate videos, captions and hashtags, and publish content to the accounts you connected, only when you request it.",
        "To show publishing status and history, troubleshoot errors, and protect the service from abuse.",
        "We do not sell your data and we do not use it for advertising.",
      ],
    },
    {
      heading: "3. TikTok data",
      body: [
        "We use TikTok's Login Kit and Content Posting API only to identify your connected account and to upload and publish the videos you choose (scopes: user.info.basic, user.info.profile, video.upload, video.publish).",
        "We do not read your followers, messages, or other private TikTok data. Tokens are stored encrypted on our server and are deleted when you disconnect.",
      ],
    },
    {
      heading: "4. Sharing with service providers",
      body: [
        "Content is sent to the providers needed to deliver the features you use: Google Gemini (AI image and text processing), TikTok and Meta (publishing), and Telegram (bot messages). Each processes data under its own privacy policy.",
        "We may disclose information if required by law.",
      ],
    },
    {
      heading: "5. Storage and security",
      body: [
        "Data is stored on our own server. Passwords are hashed, access tokens and secrets are kept server-side and never exposed to the browser, and the dashboard uses HTTPS with HTTP-only cookies.",
      ],
    },
    {
      heading: "6. Retention and deletion",
      body: [
        "Media and jobs are kept while they are needed for publishing and history, and can be deleted by the operator at any time. Social access tokens are deleted when an account is disconnected.",
        `To request deletion of your data, contact us at ${CONTACT}. You can also revoke access directly in your TikTok or Facebook settings.`,
      ],
    },
    {
      heading: "7. Children",
      body: ["The service is intended for business use and is not directed to children under 13 (or the minimum age in your country)."],
    },
    {
      heading: "8. Changes",
      body: ["We may update this policy. The date above shows the latest version."],
    },
    {
      heading: "9. Contact",
      body: [`Privacy questions or requests: ${CONTACT}, or through ${SITE}.`],
    },
  ],
};
