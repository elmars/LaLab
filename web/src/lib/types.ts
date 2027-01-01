export type ExerciseType =
  | 'hear_meaning'
  | 'read_meaning'
  | 'write_word'
  | 'say_word'
  | 'choice'
  | 'gap'
  | 'order'
  | 'transform'
  | 'translate'

export interface Exercise {
  id: string
  type: ExerciseType
  kind: 'word' | 'grammar'
  skill: string
  prompt: string
  choices: string[]
  /** Where to find the sound, below /api. */
  audio: string | null
}

export interface Pair {
  text: string
  translation: string
}

export interface WordCard {
  text: string
  meanings: string[]
  audio: { path: string; synthetic: boolean } | null
  example: (Pair & { ai: boolean }) | null
}

export interface RuleCard {
  title: string
  rule: string
  contrast: string | null
  examples: Pair[]
}

/** Something that LaLab would like to know, to talk about the learner instead of somebody else. */
export interface Question {
  key: string
  label: string
  question: string
  translation: string
  hint: string | null
  /** A sentence with ___ for the answer, or one for each pronoun. */
  frame: string | null
  frames: Record<string, string>
  pronouns: Record<string, string>
  frame_translation: string
  declinable: boolean
}

export type Known = Question & { value: string; pronoun: string | null; sentence: string }

export interface Told {
  steps: Step[] | null
  sentence: string | null
  audio: string | null
}

export type Step =
  | { type: 'about'; new: boolean; question: Question }
  | { type: 'intro'; new: boolean; word: WordCard }
  | { type: 'rule'; new: boolean; rule: RuleCard }
  | { type: 'exercise'; new: boolean; exercise: Exercise }

export interface Session {
  id: string
  steps: Step[]
}

export interface Reply {
  result: 'correct' | 'typo' | 'known_error' | 'wrong'
  final: boolean
  message: string | null
  tag: string | null
  hint_index: number | null
  solution: string | null
  rule: string | null
}

export type Mark = 'good' | 'weak' | 'unclear'

export interface MarkedWord {
  text: string
  sounds: { letters: string; mark: Mark }[]
}

/** What the speech service made of a recording. */
export interface Spoken {
  id: string | null
  verdict: 'pass' | 'deviates' | 'unsure' | 'no_speech' | 'not_recognised' | 'unavailable'
  score: number | null
  words: MarkedWord[]
  tip: { word: string; letters: string; missing: boolean; title: string | null; text: string | null } | null
  /** Only within a session. */
  final?: boolean
  solution?: string
}

export interface PracticeItem {
  kind: 'word' | 'sentence'
  id: string
  text: string
  meaning: string
  audio: string
  score: number | null
}

export interface Practice {
  words: PracticeItem[]
  sentences: PracticeItem[]
}

export interface Today {
  seconds: number
  answers: number
  solved: number
  new_words: number
}

export interface Me {
  username: string
  /** What they said they are called. Until then, the user name. */
  name: string
  language: string
  locale: string
  distinct_letters: string
  /** Whether there is a service that listens. */
  speaking: boolean
  /** Whether words can be heard. */
  listening: boolean
  today: Today
  /** Everything for today is done. Going on is always possible. */
  done: boolean
  together: { waiting: Waiting | null }
}

/** The first thing that waits for me, who it is about, and how much more there is. */
export interface Waiting {
  what: 'invitation' | 'challenge' | 'unfinished' | 'stake'
  name: string
  more: number
}

export type Who = 'me' | 'partner'
export type DuelKind = 'words' | 'voice'

export interface Duel {
  id: string
  kind: DuelKind
  status: 'open' | 'finished' | 'expired'
  challenger: Who
  expires_at: string
  /** Whether I am done, and how many tasks or tries that took so far. */
  done: boolean
  played: number
  size: number
  score: number | null
  partner_done: boolean
  /** Only once both are done. */
  result: { mine: number; theirs: number; winner: Who | null } | null
  /** What is said in a pronunciation duel. */
  word: string | null
  /** Whether there is something to hear or to say. */
  aloud: boolean
}

/** A duel with everything needed to play it. */
export type Arena = Duel & { pair: string; partner: string } & (
    | { kind: 'words'; tasks: Exercise[] }
    | { kind: 'voice'; word: string; meaning: string; audio: string }
  )

export interface DuelOffer {
  open: Duel | null
  /** How many words both need to have in common before a duel makes sense. */
  missing_words: number
}

export interface GoalPart {
  mine: number
  theirs: number
  total: number
  goal: number
  /** What one person can contribute. */
  most: number
}

export interface Stake {
  proposal: string
  text: string
  by: Who
  agreed: boolean
}

/** Everybody I learn with, or could learn with. */
export interface People {
  connected: { id: string; name: string; waiting: Exclude<Waiting['what'], 'invitation'> | null }[]
  /** Who has invited me. */
  invitations: string[]
  /** Whom I have invited. */
  invited: string[]
  people: string[]
}

/** Everything about one pair. */
export interface PairPage {
  id: string
  partner: string
  goal: { days: GoalPart; words: GoalPart; share: number }
  duels: { words: DuelOffer; voice: DuelOffer | null }
  week: { mine: number; theirs: number; stake: Stake | null }
  last_week: { mine: number; theirs: number; stake: string | null; owes: Who | null } | null
  finished: Duel[]
}

export type Skill = 'hear' | 'read' | 'write' | 'say'
export type PatternStatus = 'open' | 'practising' | 'mastered' | 'parked'

export interface Progress {
  today: Today
  days: number
  lesson: { number: number; met: number; size: number }
  /** What these lessons lead to. */
  level: { name: string; lesson: number; of: number } | null
  words: Record<Skill, { met: number; secure: number }>
  grammar: {
    id: string
    title: string
    lesson: number
    status: PatternStatus
    right: number
    of: number
  }[]
}
