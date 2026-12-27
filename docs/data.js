// The demo folder. The fingerprints are short stand-ins so the page stays
// readable; the tool itself hashes with SHA-256. Every name and size here is
// made up, and nothing is read from the visitor's device.

export const original = [
  { path: "photos/trip-01.jpg", size: 2488320, digest: "f3a1c05d9e42" },
  { path: "documents/lease.pdf", size: 1153434, digest: "9c02be7711ad" },
  { path: "documents/notes.txt", size: 812, digest: "4d7719ab30c5" },
  { path: "music/oud.mp3", size: 5872026, digest: "1be9f4c2d7a8" },
  { path: "budget.csv", size: 1331, digest: "77aa03e5b9c1" },
  { path: "empty-placeholder.txt", size: 0, digest: "e3b0c44298fc" },
];

export const changed = {
  "documents/notes.txt": { size: 940, digest: "b27f4d10ac88" },
};

export const arriving = { path: "invoices/may.pdf", size: 204800, digest: "5a19cc70e3f2" };

export const renames = { "documents/lease.pdf": "documents/lease-final.pdf" };

export const labels = {
  ar: {
    title: "مدقق النسخ الاحتياطي",
    subtitle: "قارن مجلد بنسخة منه: إيه اللي وصل، إيه اللي ناقص، إيه اللي اتغيّر، وإيه اللي اتنقل مكانه بس.",
    langButton: "EN",
    langLabel: "English",
    copyHeading: "النسخة اللي عندك",
    copyCaption: "جرّب تغيّر فيها وشوف الفحص بيقول إيه. مفيش ملفات حقيقية هنا.",
    actions: {
      edit: "عدّل الملاحظات",
      remove: "امسح صورة",
      rename: "غيّر اسم العقد",
      add: "أضف فاتورة",
      reset: "رجّع كل حاجة",
    },
    verdictHeading: "نتيجة الفحص",
    filesHeading: "ملفات النسخة",
    sizeHeader: "الحجم",
    fingerprintHeader: "البصمة",
    counts: (same, added, removed, changedCount, moved) =>
      `${same} زي ما هو · ${added} جديد · ${removed} ناقص · ${changedCount} متغيّر` +
      (moved ? ` · ${moved} اتنقل` : ""),
    holdsLine: (matched, total) =>
      total ? `النسخة فيها ${matched} من ${total} ملف من اللي كانوا في البصمة الأولى، بنفس البايتات.` : "",
    addedTitle: "موجود في النسخة ومش في الأصل",
    removedTitle: "كان في الأصل ومش في النسخة",
    changedTitle: "اتغيّرت بايتاته",
    movedTitle: "نفس البايتات، في مكان تاني",
    cleanLine: "مفيش حاجة ناقصة ومفيش حاجة اتغيّرت.",
    empty: "مفيش",
    notesHeading: "ليه البصمة بتثبت حاجة",
    notes: [
      ["البصمة مش بتتفك.", "الهاش دالة في اتجاه واحد: بتاخد البايتات وتطلع رقم. مفيش طريق من الرقم يرجع البايتات، عشان كده الملف نفسه ما بيتسربش لما تشارك بصمته."],
      ["الحجم والوقت مش دليل.", "ملف ممكن يبقى بنفس الحجم وبايتاته اتغيّرت، وملف ممكن يتنقل ويحتفظ بنفس الوقت. الحجم والوقت بيوفروا وقت بس، مش برهان."],
      ["الفحص السريع بيقول إنه سريع.", "لو الحجم والوقت زي ما هما، الأداة بتاخد البصمة القديمة وبتقول بصراحة إنها ما قرأتش الملف تاني. الأمر ⁦--deep⁩ بيقرأ كل بايت."],
      ["النقل مش ضياع.", "ملف اختفى من مسار وظهر في مسار تاني بنفس البايتات اتسمّى نقل، مش ناقص وجديد. ولو مش متأكد، بتقول الاتنين بدل ما تخمّن."],
    ],
    runHeading: "شغّله",
    runNote: "بايثون بس، من غير أي مكتبة برّه.",
    footer: "المشروع 20 من 100",
    missingChip: "ناقص",
    changedChip: "متغيّر",
    addedChip: "جديد",
    movedChip: "اتنقل",
    standIn: "البصمات هنا مختصرة للعرض؛ الأداة بتحسب SHA-256 كامل.",
  },
  en: {
    title: "Backup checker",
    subtitle: "Compare a folder with a fingerprint of it: what arrived, what went missing, what changed, and what only moved.",
    langButton: "العربية",
    langLabel: "Arabic",
    copyHeading: "The copy you have",
    copyCaption: "Change something and watch the check answer. No real files are involved.",
    actions: {
      edit: "Edit the notes",
      remove: "Delete a photo",
      rename: "Rename the lease",
      add: "Add an invoice",
      reset: "Put it all back",
    },
    verdictHeading: "What the check found",
    filesHeading: "Files in the copy",
    sizeHeader: "Size",
    fingerprintHeader: "Fingerprint",
    counts: (same, added, removed, changedCount, moved) =>
      `${same} unchanged · ${added} added · ${removed} missing · ${changedCount} changed` +
      (moved ? ` · ${moved} moved` : ""),
    holdsLine: (matched, total) =>
      total ? `The copy holds ${matched} of the ${total} files the first fingerprint listed, byte for byte.` : "",
    addedTitle: "In the copy, not in the original",
    removedTitle: "Was in the original, not in the copy",
    changedTitle: "The bytes changed",
    movedTitle: "The same bytes, at a different path",
    cleanLine: "Nothing is missing and nothing changed.",
    empty: "nothing",
    notesHeading: "Why a fingerprint proves something",
    notes: [
      ["A fingerprint does not open.", "A hash runs one way: bytes in, a number out. There is no route from the number back to the bytes, which is why sharing a fingerprint does not share the file."],
      ["Size and time are not proof.", "A file can keep its size and lose its contents, and a file can move and keep its timestamp. Size and time save work; they do not prove anything."],
      ["The fast check says that it is fast.", "When size and time are unchanged the tool keeps the earlier digest and says plainly that it did not read the file again. --deep reads every byte."],
      ["A move is not a loss.", "A file gone from one path and present at another with the same bytes is called a move, not a missing file and a new one. When the pairing is not certain, it reports both instead of guessing."],
    ],
    runHeading: "Run it",
    runNote: "Python only, no outside packages.",
    footer: "Project 20 of 100",
    missingChip: "missing",
    changedChip: "changed",
    addedChip: "added",
    movedChip: "moved",
    standIn: "Fingerprints here are shortened for the page; the tool computes a full SHA-256.",
  },
};
