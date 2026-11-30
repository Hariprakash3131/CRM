import { SENSING } from '../config/proctoring.js'
import { faceStep, headTurned } from './faceWatcher.js'
import { cooldownFilter } from './pageWatcher.js'

const face = (noseX = 0.5) => ({ keypoints: [{ x: 0.4 }, { x: 0.6 }, { x: noseX }] })

describe('faceStep (when face events fire)', () => {
  it('reports no_face only after it lasts long enough', () => {
    const s = { since: {} }
    expect(faceStep(s, [], 0)).toEqual([])
    expect(faceStep(s, [], SENSING.noFaceMs - 1)).toEqual([])
    expect(faceStep(s, [], SENSING.noFaceMs)).toEqual(['no_face'])
  })

  it('resets when the face comes back', () => {
    const s = { since: {} }
    faceStep(s, [], 0)
    faceStep(s, [face()], 3000)
    expect(faceStep(s, [], 4000)).toEqual([])
    expect(faceStep(s, [], 4000 + SENSING.noFaceMs)).toEqual(['no_face'])
  })

  it('reports a second face faster than looking away', () => {
    const s = { since: {} }
    faceStep(s, [face(), face()], 0)
    expect(faceStep(s, [face(), face()], SENSING.multipleFacesMs)).toEqual(['multiple_faces'])
  })

  it('detects a turned head from the nose position', () => {
    expect(headTurned(face(0.5))).toBe(false)
    expect(headTurned(face(0.62))).toBe(true)
    const s = { since: {} }
    faceStep(s, [face(0.62)], 0)
    expect(faceStep(s, [face(0.62)], SENSING.lookingAwayMs)).toEqual(['looking_away'])
  })
})

describe('cooldownFilter', () => {
  it('drops repeats of the same kind inside the cooldown only', () => {
    let t = 0
    const allow = cooldownFilter(1000, () => t)
    expect(allow('tab_switch')).toBe(true)
    expect(allow('tab_switch')).toBe(false)
    expect(allow('copy_paste')).toBe(true)
    t = 1000
    expect(allow('tab_switch')).toBe(true)
  })
})
