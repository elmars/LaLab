export type ExerciseType =
  | 'hear_meaning'
  | 'read_meaning'
  | 'write_word'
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
  audio: string | null
}

export interface Pair {
  text: string
  translation: string
}

export interface WordCard {
  text: string
  meanings: string[]
  audio: { file: string; synthetic: boolean } | null
  example: (Pair & { ai: boolean }) | null
}

export interface RuleCard {
  title: string
  rule: string
  contrast: string | null
  examples: Pair[]
}

export type Step =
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

export interface Me {
  username: string
  language: string
  locale: string
  distinct_letters: string
}

export type Skill = 'hear' | 'read' | 'write' | 'say'
export type PatternStatus = 'open' | 'practising' | 'mastered' | 'parked'

export interface Progress {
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
