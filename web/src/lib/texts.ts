// Everything the learner reads that does not come from a language pack.

import type { DuelKind, Waiting } from './types'

const minutes = (seconds: number) => {
  const whole = Math.floor(seconds / 60)
  return whole === 1 ? '1 Minute' : `${whole} Minuten`
}

export const texts = {
  greeting: (name: string) => `Hallo ${name}`,
  learn: 'Heute lernen',
  learnHint: 'Höchstens 20 Minuten, mit Neuem',
  more: 'Weiterlernen',
  moreHint: 'Neue Wörter und freie Übung, so lange du magst',
  practise: 'Aussprache üben',
  practiseHint: 'Wörter und Sätze sprechen und prüfen lassen',
  quiet: 'Leise lernen',
  quietHint: 'Ohne Sprechen und Zuhören',
  doneToday: 'Dein Tagespensum ist geschafft.',
  learnedToday: (seconds: number) =>
    seconds < 60 ? 'Heute noch keine Minute gelernt' : `Heute ${minutes(seconds)} gelernt`,
  todayLabel: 'Heute gelernt',
  review: 'Kurz wiederholen',
  reviewHint: 'Etwa 7 Minuten, nichts Neues',
  progress: 'Fortschritt',
  back: 'Zurück',
  leave: 'Einheit beenden',

  nothingDue: 'Gerade ist nichts fällig',
  nothingDueHint: 'Du hast alles wiederholt. Mit „Weiterlernen“ gibt es trotzdem mehr.',

  aQuestionForYou: 'Eine Frage an dich',
  whichPronoun: 'Wie sprichst du von dieser Person?',
  onlyNames: 'Bitte nur einen Namen oder Ort, ohne Ziffern und Sonderzeichen.',
  save: 'Antworten',
  cancel: 'Abbrechen',
  notForMe: 'Trifft auf mich nicht zu',
  askLater: 'Frag mich später',
  nowPersonal: 'Ab jetzt kommt das in deinen Sätzen vor.',
  whereItGoes: 'Andere sehen deine Antworten nicht, nur deinen Namen, falls ihr verbunden seid. Ändern oder löschen kannst du sie unter „Fortschritt“.',
  whereItGoesWithVoice:
    'Andere sehen deine Antworten nicht, nur deinen Namen, falls ihr verbunden seid. Zum Vorlesen und Prüfen geht der Satz an den Sprachdienst. ' +
    'Ändern oder löschen kannst du sie unter „Fortschritt“.',
  aboutYou: 'Was LaLab über dich weiß',
  aboutYouHint: 'Diese Antworten stecken in deinen Sätzen. Wer mit dir verbunden ist, sieht nur deinen Namen.',
  nothingKnown: 'Noch nichts. LaLab fragt dich in den Lektionen danach.',
  change: 'Ändern',
  forget: 'Löschen',

  newWord: 'Neues Wort',
  newRule: 'Neue Regel',
  writtenByAi: 'Beispielsatz von einer KI',
  next: 'Weiter',
  listen: 'Anhören',
  listenSlowly: 'Langsam',
  noSound: 'Der Ton ist gerade nicht verfügbar.',
  syntheticVoice: 'Künstliche Stimme',

  instructions: {
    hear_meaning: 'Was hörst du?',
    read_meaning: 'Was heißt das auf Deutsch?',
    write_word: 'Schreib das Wort: Nomen mit Artikel, Verben in der Gegenwart',
    say_word: 'Sprich das Wort: Nomen mit Artikel, Verben in der Gegenwart',
    choice: 'Was passt?',
    gap: 'Was fehlt?',
    order: 'Bring die Wörter in die richtige Reihenfolge',
    transform: 'Forme den Satz um',
    translate: 'Übersetze',
  },
  answerLabel: 'Deine Antwort',
  yourSentence: 'Dein Satz',
  availableWords: 'Verfügbare Wörter',
  check: 'Prüfen',
  checkAgain: 'Nochmal prüfen',
  giveUp: 'Weiß ich nicht',

  right: 'Richtig',
  almost: 'Noch nicht ganz',
  wrong: 'Leider falsch',
  gaveUp: 'So ist es richtig',
  solution: 'Richtig ist',
  rule: 'Die Regel dazu',
  comesBack: 'Die Aufgabe kommt am Ende noch einmal.',
  typo: 'Richtig, nur ein kleiner Tippfehler.',
  notYet: 'Das stimmt noch nicht. Versuch es noch einmal.',
  lookAtMarked: 'Schau dir die markierte Stelle noch einmal an.',
  wordsMissing: 'Am Ende fehlt noch etwas.',
  articleMissing: 'Der Artikel fehlt.',
  articleWrong: 'Der Artikel stimmt nicht.',
  otherForm: 'Das ist eine andere Form dieses Wortes. Gefragt sind Nomen in der Einzahl mit Artikel und Verben in der Gegenwart.',

  speak: 'Jetzt sprechen',
  speakAgain: 'Noch einmal sprechen',
  stopSpeaking: 'Fertig',
  listening: 'Ich höre zu …',
  checking: 'Wird geprüft …',
  score: (points: number) => `${points} von 100 Punkten`,
  verdict: {
    pass: 'Klingt gut',
    deviates: 'Fast, eine Stelle üben wir noch',
    unsure: 'Wohl richtig, ganz sicher bin ich nicht',
    no_speech: 'Ich habe nichts gehört. Sprich etwas näher am Mikrofon.',
    not_recognised: 'Das habe ich nicht als das gesuchte Wort erkannt.',
    unavailable: 'Die Prüfung ist gerade nicht erreichbar. Vergleich dich selbst mit dem Vorbild.',
  },
  tipAt: (letters: string, word: string) =>
    letters.toLowerCase() === word.toLowerCase() ? `„${word}“` : `„${letters}“ in „${word}“`,
  tipMissing: (word: string) => `„${word}“ hat gefehlt.`,
  tipListen: 'Hör dir das Vorbild noch einmal an und achte genau auf diese Stelle.',
  compare: 'Vorbild und deine Aufnahme',
  dispute: 'Das stimmt nicht',
  disputed: 'Notiert. Häufen sich solche Meldungen, bewertet die App diesen Laut nicht mehr.',
  typeInstead: 'Lieber schreiben',
  withoutSpeaking: 'Ohne Sprechen weiter',
  microphone: {
    denied: 'Die App darf das Mikrofon nicht nutzen. Erlaube es in den Einstellungen des Browsers.',
    missing: 'Es wurde kein Mikrofon gefunden.',
    unsupported: 'Dieser Browser kann nicht aufnehmen.',
  },
  words: 'Wörter',
  sentences: 'Sätze',
  nextItem: 'Nächstes',
  position: (n: number, all: number) => `${n} von ${all}`,
  noPractice: 'Hier gibt es noch nichts zu üben. Lern zuerst ein paar Wörter.',

  report: 'Fehler in der Aufgabe melden',
  reportConfirm: 'Wirklich melden? Dann kommt die Aufgabe bei euch nicht mehr vor.',
  reported: 'Gemeldet. Die Aufgabe kommt nicht mehr vor.',

  done: 'Geschafft',
  doneCount: (firstTry: number, all: number) =>
    `${firstTry} von ${all} Aufgaben waren beim ersten Versuch richtig.`,
  missed: 'Das kommt bald wieder',
  doneTime: (seconds: number) => `Heute hast du ${minutes(seconds)} gelernt.`,
  home: 'Zur Startseite',

  today: 'Heute',
  days: (n: number) => (n === 1 ? 'Dein erster Lerntag' : `Dein ${n}. Lerntag`),
  newWords: 'Neue Wörter',
  solved: 'Aufgaben gelöst',
  solvedOf: (solved: number, all: number) => (all ? `${solved} von ${all}` : '0'),
  time: 'Lernzeit',
  minutes,
  lessonWords: (met: number, size: number) => `${met} von ${size} Wörtern kennengelernt`,

  wordsHeading: 'Wörter',
  wordsExplained:
    'Langfristig sicher heißt: Du behältst das Wort voraussichtlich drei Wochen. Das braucht Wiederholungen ' +
    'an mehreren Tagen und steht deshalb am Anfang bei allen auf 0.',
  skills: { hear: 'Hören', read: 'Lesen', write: 'Schreiben', say: 'Sprechen' },
  practised: (met: number) => `${met} geübt`,
  secure: (secure: number) => `${secure} langfristig sicher`,
  notMet: 'noch nicht geübt',
  grammarHeading: 'Grammatik',
  lesson: (n: number) => `Lektion ${n}`,
  status: {
    open: 'kommt noch',
    practising: 'in Übung',
    mastered: 'sitzt',
    parked: 'kommt später wieder',
  },
  level: (name: string, lesson: number, of: number) => `Auf dem Weg zu ${name}: Lektion ${lesson} von ${of}`,
  laterRules: 'Weitere Regeln kommen mit den nächsten Lektionen.',
  lastAnswers: (right: number, of: number) => `Zuletzt ${right} von ${of} richtig`,

  together: 'Zu zweit',
  togetherHint: (waiting: Waiting | null) => {
    if (!waiting) return 'Gemeinsames Wochenziel und Duelle'
    const { what, name, more } = waiting
    const hint = {
      invitation: `Einladung von ${name}`,
      challenge: `${name} hat dich herausgefordert`,
      unfinished: `Dein Duell mit ${name} wartet`,
      stake: `${name} schlägt einen Einsatz vor`,
    }[what]
    return more ? `${hint}, und noch mehr` : hint
  },
  waitingHere: {
    challenge: 'Hat dich herausgefordert',
    unfinished: 'Euer Duell wartet auf dich',
    stake: 'Schlägt einen Einsatz vor',
  },
  nothingWaits: 'Wochenziel und Duelle',
  togetherWith: (name: string) => `Du und ${name}`,
  you: 'Du',
  togetherExplained:
    'Lernt zu zweit: mit einem gemeinsamen Wochenziel und Duellen, die jeder spielt, wann es passt. ' +
    'Du kannst dich mit mehreren verbinden.',
  invitationFrom: (name: string) => `${name} möchte mit dir zusammen lernen.`,
  invitationMeans: 'Ihr seht dann gegenseitig eure Beiträge zum Wochenziel und die Ergebnisse eurer Duelle.',
  accept: 'Annehmen',
  decline: 'Ablehnen',
  inviteHeading: 'Wen möchtest du einladen?',
  others: 'Mit jemand anderem lernen',
  invite: (name: string) => `${name} einladen`,
  invited: (name: string) => `Deine Einladung an ${name} ist unterwegs.`,
  withdraw: 'Einladung zurückziehen',
  nobodyThere: 'Hier ist gerade niemand, den du einladen könntest. Wer LaLab einmal geöffnet hat, erscheint hier.',
  endTogether: 'Verbindung beenden',
  endConfirm: 'Dann werden eure Duelle und Einsätze gelöscht, auch das Ergebnis dieser Woche.',
  endYes: 'Ja, beenden',
  endNo: 'Nein, zurück',

  goal: 'Euer Wochenziel',
  goalShare: (share: number) => (share >= 1 ? 'Geschafft, zusammen.' : `Zu ${Math.floor(share * 100)} % geschafft`),
  goalParts: { days: 'Lerntage', words: 'Wörter, die sitzen' },
  goalBoth: 'Zusammen',
  of: (n: number, all: number) => `${n} von ${all}`,
  goalExplained: (days: number, words: number) =>
    `Ein Lerntag hat mindestens zehn Antworten. Ein Wort sitzt, wenn du es an einem späteren Tag noch weißt. ` +
    `Pro Person zählen höchstens ${days} Tage und ${words} Wörter.`,

  duels: 'Duelle',
  duelKinds: { words: 'Wortduell', voice: 'Aussprache-Duell' } satisfies Record<DuelKind, string>,
  duelStart: {
    words: 'Bis zu zehn Wörter, die ihr beide kennt',
    voice: 'Ein Wort, drei Versuche, der beste zählt',
  } satisfies Record<DuelKind, string>,
  duelMissing: (missing: number) =>
    missing === 1
      ? 'Dafür fehlt euch noch ein Wort, das ihr beide schon einmal richtig hattet.'
      : `Dafür fehlen euch noch ${missing} Wörter, die ihr beide schon einmal richtig hattet.`,
  challenged: (name: string) => `${name} hat dich herausgefordert`,
  yourTurn: 'Du bist an der Reihe',
  goOn: (n: number, all: number) => `Weiter geht es, ${n} von ${all} sind gespielt`,
  partnerPlayed: (name: string) => `${name} hat schon gespielt`,
  waitingFor: (name: string) => `Jetzt ist ${name} dran. Das Ergebnis seht ihr, wenn beide gespielt haben.`,
  needsSound: 'Mit Hören oder Sprechen, also nichts für leise Momente',
  openUntil: (date: string) =>
    `Offen bis ${new Date(date).toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' })}`,
  duelScore: {
    words: (score: number, all: number) => `Du hast ${score} von ${all} richtig.`,
    voice: (score: number) => `Dein bester Versuch hat ${score} Punkte.`,
  },
  duelPause: 'Duell unterbrechen',
  sameWord: 'Sprich dieses Wort',
  tryOf: (n: number, all: number) => `Versuch ${n} von ${all}`,
  best: (score: number) => `Bisher ${score} Punkte`,
  keepBest: 'Dabei bleiben',
  played: 'Gespielt',
  goesTo: (name: string | null) => `Das Duell geht an ${name ?? 'dich'}`,
  draw: 'Unentschieden',
  voiceDraw: 'Weniger als drei Punkte Unterschied sind nicht sicher messbar.',
  expired: 'Abgelaufen',
  expiredExplained: 'Nach sieben Tagen endet ein Duell ohne Ergebnis.',
  anotherDuel: 'Noch ein Duell',
  toTogether: 'Zurück zu euch',
  lastDuels: 'Letzte Duelle',

  thisWeek: 'Diese Woche',
  duelsWon: 'Gewonnene Duelle',
  stake: 'Einsatz',
  stakeQuestion: 'Worum spielt ihr diese Woche?',
  stakeHint: 'Zum Beispiel: deckt am Sonntag den Tisch. Einlösen muss es, wer weniger Duelle gewinnt.',
  propose: 'Vorschlagen',
  stakeMine: (name: string) => `Dein Vorschlag. ${name} muss noch zustimmen.`,
  stakeTheirs: (name: string) => `Vorschlag von ${name}`,
  stakeAgreed: 'Abgemacht, bis Sonntag',
  agree: 'Einverstanden',
  changeStake: 'Ändern',
  otherStake: 'Etwas anderes vorschlagen',
  lastWeek: 'Letzte Woche',
  owes: (name: string | null) => (name === null ? 'Du löst den Einsatz ein.' : `${name} löst den Einsatz ein.`),
  owesNobody: 'Unentschieden, niemand muss etwas einlösen.',

  loading: 'Lädt …',
  failure: {
    offline: 'Keine Verbindung zum Server.',
    'signed-out': 'Du bist nicht mehr angemeldet.',
    server: 'Der Server hat gerade ein Problem.',
    refused: 'Diese Einheit ist nicht mehr gültig.',
  },
  retry: 'Nochmal versuchen',
  signIn: 'Neu anmelden',
}
