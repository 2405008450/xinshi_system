<template>
  <svg viewBox="0 0 100 80" fill="none" stroke="#373349" stroke-width="3"
    stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">
    <ellipse cx="50" cy="72" rx="34" ry="4.5" fill="#354969" opacity=".1" stroke="none"/>
    <g :transform="poses[face]">
      <!-- 耳朵和毛色 -->
      <path v-if="face === 'angry'" fill="var(--fur)" d="M14 32L12 12Q12 7 19 10L36 18L42 12L47 17L54 8L59 17L66 13L68 18L84 9Q90 7 88 17L86 32L95 39L88 42L96 54L87 53L89 63L80 60Q73 71 50 71T20 60L11 63L13 53L4 54L12 42L5 39Z"/>
      <path v-else fill="var(--fur)" d="M15 32L15 13Q15 5 22 9L38 18Q50 15 62 18L78 9Q85 5 85 13L85 32Q95 44 87 58Q80 71 50 71Q20 71 13 58Q5 44 15 32Z"/>
      <path fill="#f38c8c" stroke="none" d="M20 28L20 14L33 21ZM80 28L80 14L67 21Z"/>
      <path v-if="face === 'shock'" fill="#6879d3" opacity=".66" stroke="none" d="M17 32L19 22Q50 14 81 22L83 32Q50 43 17 32Z"/>
      <path v-if="!['angry','boom','party'].includes(face)" d="M42 22L44 26M50 21V27M58 22L56 26" stroke-width="4" opacity=".27"/>
      <ellipse cx="50" cy="56" rx="24" ry="13" fill="white" stroke="none" opacity=".46"/>
      <g v-for="side in [1,-1]" :key="side" :transform="side === 1 ? '' : 'translate(100 0) scale(-1 1)'">
        <path d="M16 47L5 44M16 53L6 56" stroke-width="2.5"/>
        <ellipse cx="23" cy="49" rx="6" ry="3.6" fill="#fa7881" opacity=".75" stroke="none"/>

        <!-- 两眼共用轮廓，眨眼、挑眉和斜视保留左右差异 -->
        <path v-if="['laugh','tears','adore','smile','thanks','party'].includes(face)"
          d="M25 41Q33 28 41 41" stroke-width="4.5"/>
        <path v-else-if="['roll','panic'].includes(face) || (face === 'wink' && side < 0)"
          d="M25 33L40 39L25 44" stroke-width="4"/>
        <path v-else-if="face === 'smitten'" d="M33 49Q14 36 25 30Q30 27 33 33Q37 27 42 30Q52 36 33 49Z" fill="#ff3d65" stroke="#a82e52" stroke-width="2"/>
        <g v-else-if="face === 'cool'">
          <path fill="#292b42" d="M18 33H46Q46 48 34 48Q22 48 18 33Z"/>
          <path stroke="#a2deff" d="M25 40L29 36M32 42L37 37" stroke-width="2.6"/>
        </g>
        <g v-else-if="face === 'sleepy' || face === 'sob'">
          <path d="M24 38Q32 45 41 38" stroke-width="4"/>
          <path v-if="face === 'sob'" d="M25 41Q32 46 39 41L43 69Q31 74 20 65Z" fill="#75d9ff" stroke="#468cca" stroke-width="2"/>
          <path v-if="face === 'sob'" d="M29 48L27 60" stroke="white"/>
        </g>
        <g v-else-if="face === 'angry' || face === 'puff'">
          <path v-if="face === 'angry'" d="M22 32L44 40Q26 53 22 32Z" fill="white"/>
          <path d="M22 31L44 39" stroke-width="4.5"/>
          <circle cx="36" cy="40" r="3.5" fill="#373349" stroke="none"/>
        </g>
        <g v-else-if="face === 'giggle' || face === 'awkward'">
          <path :d="face === 'giggle' ? 'M25 39Q32 42 40 37' : 'M25 38H40'" stroke-width="4"/>
          <path v-if="face === 'awkward'" d="M33 38V42" stroke-width="4"/>
        </g>
        <g v-else-if="face === 'plead' || face === 'angel'">
          <circle cx="33" cy="39" r="10" fill="#373349"/>
          <circle cx="30" cy="35" r="4" fill="white" stroke="none"/>
          <circle cx="38" cy="41" r="2" fill="white" stroke="none"/>
          <path v-if="face === 'plead'" d="M25 45Q33 39 41 45Q33 53 25 45Z" fill="#85e0ff" stroke="none"/>
          <path v-if="face === 'plead'" d="M24 28L33 24"/>
        </g>
        <g v-else-if="['shock','surprise','think'].includes(face) || (face === 'confused' && side > 0)">
          <circle cx="33" cy="38" :r="face === 'think' ? 8 : 10" fill="white"/>
          <circle :cx="face === 'think' ? (side > 0 ? 36 : 30) : 33" :cy="face === 'think' ? 35 : 38" r="3.5" stroke="none" fill="#373349"/>
          <path v-if="face === 'confused'" d="M25 27L36 23" stroke-width="3.5"/>
        </g>
        <path v-else-if="face === 'confused'" d="M24 38H39M26 31L38 34" stroke-width="4"/>
        <path v-else-if="face === 'boom'" d="M26 33L40 46M40 33L26 46" stroke-width="4"/>
        <g v-else>
          <ellipse cx="33" cy="38" rx="5.5" ry="7" fill="#373349"/>
          <circle cx="31" cy="35" r="2.3" fill="white" stroke="none"/>
        </g>
        <path v-if="face === 'tears' || face === 'roll'" d="M25 41Q3 42 5 53Q9 65 25 41Z" fill="#73d5fe" stroke="#397eba" stroke-width="2.4"/>
      </g>

      <!-- 嘴型、虎牙和舌头 -->
      <g v-if="['joy','laugh','tears','roll','party'].includes(face)">
        <path d="M32 46Q50 51 68 46Q66 66 50 66Q34 66 32 46Z" fill="#963e55"/>
        <path d="M39 60Q50 53 61 60Q50 70 39 60Z" fill="#ff98a0" stroke="none"/>
        <path d="M37 48L45 49L40 55Z" fill="white" stroke="none"/>
      </g>
      <path v-else-if="face === 'angry' || face === 'panic'" fill="#a73e4b" d="M34 62L40 48L46 51L51 46L56 51L61 48L67 62Z"/>
      <ellipse v-else-if="face === 'shock' || face === 'sob'" cx="50" cy="56" rx="8" ry="11" fill="#823f57"/>
      <ellipse v-else-if="face === 'surprise' || face === 'boom' || face === 'smitten'" cx="50" cy="54" rx="6" ry="7" fill="#f97789"/>
      <path v-else-if="face === 'awkward'" d="M38 50H62L60 57H40Z" fill="white"/>
      <path v-else-if="face === 'confused' || face === 'think'" d="M44 53L56 51"/>
      <path v-else-if="face === 'plead'" d="M43 57Q50 49 57 57"/>
      <path v-else-if="face === 'puff'" d="M44 52L50 50L56 52L51 56L56 59H45" fill="#fb827b"/>
      <g v-else-if="face === 'sleepy'">
        <ellipse cx="50" cy="53" rx="4" ry="3" fill="#ac4553"/>
        <path d="M50 56V68Q50 74 54 74T56 66L54 56Z" fill="#99dcff" stroke="#649ac6" stroke-width="1.8"/>
      </g>
      <path v-else-if="face === 'cool' || face === 'giggle'" d="M40 52Q52 60 63 48"/>
      <path v-else d="M40 49Q44 58 50 49Q56 58 60 49" stroke-width="3.4"/>
      <path v-if="face === 'cool'" d="M46 34H54"/>

      <!-- 动作和配件 -->
      <g v-if="['joy','adore','shock','panic','puff','plead'].includes(face)">
        <g v-for="side in [1,-1]" :key="side" :transform="side === 1 ? '' : 'translate(100 0) scale(-1 1)'">
          <g v-if="face === 'joy'">
            <path d="M23 70Q12 71 5 56Q1 45 10 44Q19 42 25 62" fill="var(--fur)"/>
            <circle cx="13" cy="53" r="4" fill="#ff9195" stroke="none"/>
            <path d="M4 34L9 38M6 24L10 30" stroke="#f09827"/>
          </g>
          <path v-else-if="face === 'panic'" d="M8 63Q3 46 13 28L11 25Q13 17 20 22Q27 18 28 28L19 44L21 59Z" fill="var(--fur)"/>
          <g v-else-if="face === 'puff'">
            <path d="M21 44Q3 49 14 62Q24 74 39 59" fill="var(--fur)"/>
            <ellipse cx="23" cy="54" rx="7" ry="4" stroke="none" fill="#f37d6a"/>
            <path d="M11 34Q1 34 5 28Q2 21 9 22" fill="white" stroke="#7786a5" stroke-width="2.3"/>
          </g>
          <path v-else-if="face === 'plead'" d="M33 72Q31 61 40 61Q50 61 49 73Q42 77 33 72Z" fill="var(--fur)"/>
          <path v-else d="M17 66Q5 58 13 49Q21 42 27 58L29 67Q24 73 17 66Z" fill="var(--fur)"/>
        </g>
      </g>
      <g v-if="face === 'adore'" fill="#ff6180" stroke="#b42f56" stroke-width="2">
        <path d="M50 18Q34 7 43 4Q47 2 50 7Q55 1 59 5Q64 10 50 18Z"/>
        <path d="M85 38Q72 23 82 22Q86 21 87 26Q94 20 96 26Q98 32 85 38Z"/>
      </g>
      <g v-else-if="face === 'awkward'">
        <path d="M76 15Q61 37 76 37Q91 37 76 15Z" fill="#7ad9ff" stroke-width="2.5"/>
        <path d="M11 61L6 71M18 64L14 75M25 67L22 77" stroke="#888baa" stroke-width="2.8"/>
      </g>
      <path v-else-if="face === 'think'" fill="var(--fur)" d="M65 71Q58 63 50 64L42 60Q40 55 47 56L58 57L68 49Q77 46 75 54L68 63L74 67"/>
      <g v-else-if="face === 'giggle'">
        <path d="M37 69Q30 64 34 57Q31 50 38 49Q41 42 47 46Q54 43 56 51Q62 53 55 64Q47 73 37 69Z" fill="var(--fur)"/>
        <path d="M38 49L40 53M47 46L48 51" stroke-width="2"/>
        <path d="M87 22L94 15M90 29L97 27" stroke="#cb78ae"/>
      </g>
      <g v-else-if="face === 'thumb'">
        <path fill="var(--fur)" d="M60 72L55 58Q66 53 68 43Q69 35 76 38Q81 41 78 50L89 50Q97 52 92 59Q95 66 89 67Q89 75 81 75Z"/>
        <path d="M85 58H92M83 66H89" stroke-width="2.2"/>
      </g>
      <g v-else-if="face === 'ok'">
        <path d="M68 61L63 49Q62 41 70 45L74 50L74 40Q78 34 82 40L82 50L88 43Q95 42 93 50L90 56Q98 66 88 73Q72 79 68 61Z" fill="var(--fur)"/>
        <circle cx="80" cy="62" r="6" fill="white"/>
      </g>
      <g v-else-if="face === 'thanks'">
        <path d="M29 67Q37 65 42 51Q47 43 50 50Q53 43 58 51Q63 65 71 67L64 74Q55 73 50 68Q45 73 36 74ZM50 50V68" fill="var(--fur)"/>
      </g>
      <g v-else-if="face === 'shake'">
        <path d="M15 60L33 55Q43 49 52 58L66 65Q70 72 58 75L41 72L34 68L20 71Z" fill="var(--fur)"/>
        <path d="M84 59L67 56Q59 51 51 54L40 61Q39 69 53 62L67 71L80 70Z" fill="#ffc06c"/>
        <path d="M44 69L49 74M52 69L58 74M30 49L26 44M71 49L75 44" stroke-width="2.2"/>
      </g>
      <g v-else-if="face === 'heart'">
        <path d="M50 77Q16 56 32 46Q41 41 50 52Q59 41 68 46Q84 56 50 77Z" fill="#ff4671" stroke="#ae2950"/>
        <path d="M26 57Q40 55 37 67Q29 76 20 63M74 57Q60 55 63 67Q71 76 80 63" fill="var(--fur)"/>
      </g>
    </g>
    <g v-if="['wink','cool','thanks','thumb','ok'].includes(face)" fill="#ffda53" stroke="#996018" stroke-width="2">
      <path d="M83 4L87 14L96 17L87 21L83 31L79 21L70 17L79 14Z"/>
      <path v-if="face !== 'wink'" d="M11 34L14 40L20 43L14 45L11 52L8 45L2 43L8 40Z"/>
    </g>
    <path v-else-if="face === 'sleepy'" d="M43 15H53L43 25H53M61 4H76L61 17H76" stroke="#6359ac" stroke-width="4"/>
    <path v-else-if="face === 'think' || face === 'confused'" d="M73 12C72 0 96 1 92 13Q91 17 84 20V23M84 30V30.5" stroke="#8b4eba" stroke-width="5"/>
    <path v-else-if="face === 'surprise'" d="M48 4L49 18M49 25V25.5" stroke-width="6" stroke="#de4045"/>
    <path v-else-if="face === 'angry'" d="M76 5Q78 13 70 11M89 9Q81 15 82 6M72 17Q80 16 78 25M85 24Q82 17 91 17" stroke="#bf122f" stroke-width="3.8"/>
    <g v-else-if="face === 'panic' || face === 'boom'">
      <path v-if="face === 'boom'" d="M26 27L14 15L32 17L28 4L44 11L51 2L58 13L76 5L69 18L88 18L74 28Z" fill="#ffda5a" stroke="#eb5347"/>
      <path v-else d="M26 10L34 5L39 13L48 4L56 13L63 4L71 11" stroke="#dc4377" stroke-width="4"/>
    </g>
    <ellipse v-else-if="face === 'angel'" cx="50" cy="10" rx="25" ry="6" stroke="#eaa31a" fill="#fff4aa" stroke-width="4"/>
    <g v-else-if="face === 'party'">
      <path fill="#8a7acf" d="M34 24L42 3L62 23Q50 28 34 24Z"/>
      <path d="M39 14L50 11M49 22L56 19" stroke="#ffe26a" stroke-width="4"/>
      <path d="M5 31L11 35M79 8L87 4M92 48L97 44" stroke="#ef5573" stroke-width="5"/>
      <path d="M8 59L4 65M93 21L89 28M19 10L14 5" stroke="#36bbab" stroke-width="5"/>
    </g>
  </svg>
</template>

<script setup>
defineProps({ face: { type: String, required: true } })
const poses = {
  roll: 'translate(50 43) rotate(-32) scale(.84) translate(-50 -40)',
  flip: 'rotate(180 50 40)',
  confused: 'rotate(-9 50 40)',
  sleepy: 'translate(0 22) scale(1 .74)',
  boom: 'translate(4 15) scale(.92 .84)',
  angel: 'translate(3 8) scale(.94 .92)',
  party: 'translate(2 5) scale(.96 .94)',
}
</script>
