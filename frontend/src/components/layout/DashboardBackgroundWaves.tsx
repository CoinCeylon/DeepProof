import { useId } from 'react'

export function DashboardBackgroundWaves() {
  const id = useId()

  return (
    <div className="dp-dashboard-background-waves" aria-hidden="true">
      <svg
        viewBox="0 0 1440 900"
        preserveAspectRatio="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <radialGradient
            id={`${id}-purple`}
            gradientUnits="userSpaceOnUse"
            cx="0"
            cy="220"
            r="440"
            gradientTransform="translate(0 66) scale(1 .7)"
          >
            <stop offset="0%" stopColor="#7924CE" stopOpacity=".78" />
            <stop offset="35%" stopColor="#5920A0" stopOpacity=".45" />
            <stop offset="70%" stopColor="#352064" stopOpacity=".12" />
            <stop offset="100%" stopColor="#352064" stopOpacity="0" />
          </radialGradient>

          <radialGradient
            id={`${id}-teal`}
            gradientUnits="userSpaceOnUse"
            cx="1440"
            cy="180"
            r="420"
          >
            <stop offset="0%" stopColor="#0D9488" stopOpacity=".55" />
            <stop offset="35%" stopColor="#087D86" stopOpacity=".32" />
            <stop offset="70%" stopColor="#064E59" stopOpacity=".08" />
            <stop offset="100%" stopColor="#064E59" stopOpacity="0" />
          </radialGradient>
        </defs>

        <path
          d="M0 245
             C85 270 115 330 245 310
             C365 290 420 225 540 240
             L540 0 L0 0 Z"
          fill={`url(#${id}-purple)`}
        />

        <path
          d="M1440 185
             C1320 215 1290 365 1160 400
             C1040 435 970 400 900 460
             L900 900 L1440 900 Z"
          fill={`url(#${id}-teal)`}
        />
      </svg>
    </div>
  )
}
