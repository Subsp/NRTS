// SVG paths stay mounted between the idle and authenticated phases.
// Every pulse follows its own copper trace. No external assets or timers while idle.
export function loginScene(){
 const leads=[
  'M-32 126H97L185 177H245L325 223','M-22 160H93L165 202H237L309 244',
  'M78 477H185L270 428H309L357 400','M35 509H182L282 451H327L384 418',
  'M690 90H567L505 126V171L463 195','M690 116H577L532 142V189L486 216',
  'M690 485H574L509 447H464L422 422','M690 453H587L509 408H489L459 391',
  'M375 -40V61L328 88V151','M410 646V565L467 532V469'
 ]
 const circuit=leads.map((d,i)=>`<g style="--delay:${-i*.81}s"><path class="trace" d="${d}"/><path class="pulse" d="${d}" pathLength="100"/></g>`).join('')
 const hex='M0 -108 185 -1 185 2 0 109 -185 2 -185 -1Z'
 const pins=[[-185,0],[-92,-54],[0,-108],[92,-54],[185,0],[92,55],[0,109],[-92,55]]
 const plates=[3,2,1,0].map(i=>{
  const lift=146+i*67,cap=i===0
  return `<g transform="translate(386 ${lift+65})"><g class="plane p${i}" style="--drift:${i*3+3}px;--offset:${(1.5-i)*54}px;--delay:${-i*.63}s">
   <path d="M-185 1 0 108 185 1V10L0 117 -185 10Z" fill="#151b1e" stroke="#ac8f45" stroke-width=".9"/>
   <path d="${hex}" fill="url(#plate)" stroke="${cap?'#ffdc72':'#b39345'}" stroke-width="${cap?1.8:1.25}"/>
   <path d="M0 -94 162 0 0 94 -162 0Z" stroke="#f3c642" stroke-opacity=".35"/>
   <path d="M-174 7 0 107 174 7" class="rim" stroke-linecap="round" stroke-width="2.2"/>
   ${cap?`<g transform="matrix(1 .577 -1 .577 0 0)">
      <rect x="-72" y="-72" width="144" height="144" rx="7" fill="url(#chip)" stroke="#947c3e"/>
      <rect x="-52" y="-52" width="104" height="104" rx="6" fill="#24292b" stroke="#ffda68" stroke-width="1.7"/>
      ${Array.from({length:8},(_,j)=>{const p=-42+12*j;return `<path d="M${p} -56v-10M${p} 56v10M-56 ${p}h-10M56 ${p}h10" stroke="#d3b158" stroke-width="3"/>`}).join('')}
      <g transform="matrix(.5 -.5 .64 .64 0 0)">
       <g class="die" transform="scale(1.48) translate(-24 -24)"><path fill="#ffdb61" d="M7 39V9h7l18 20V9h8v30h-7L15 20v19H7Z"/><path fill="#fff" d="M7 42h8l-2 3H5zM34 3h9l-2 3h-9z"/></g>
       <path class="confirmed" pathLength="1" d="M-28 0 -9 20 29 -21" stroke="#ffe28a" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
     </g>`:`<path d="M-140 -10h70l49 28h92l49 28 M-122 11h42l44 25h81l44 25 M94 -32H61L8 -1h-65" stroke="#c1a154" stroke-opacity=".63"/>`}
   ${pins.map(([x,y])=>`<circle cx="${x}" cy="${y}" r="3.5" stroke="#22292c" fill="#ffda68"/>`).join('')}
   </g></g>`
 }).join('')
 return `<svg class="login-art" viewBox="0 0 650 620" fill="none" aria-hidden="true">
 <defs>
  <linearGradient id="plate" x1="0" y1="0" x2=".85" y2="1"><stop stop-color="#434237"/><stop offset=".5" stop-color="#303435"/><stop offset="1" stop-color="#242829"/></linearGradient>
  <linearGradient id="chip" x1="0" y1="0" x2="1" y2=".8"><stop stop-color="#5f5533"/><stop offset="1" stop-color="#302f27"/></linearGradient>
  <radialGradient id="beam"><stop stop-color="#faca47" stop-opacity=".28"/><stop offset="1" stop-color="#faca47" stop-opacity="0"/></radialGradient>
 </defs>
 <g class="circuit">${circuit}</g>
 <ellipse cx="386" cy="340" rx="250" ry="243" fill="url(#beam)" class="halo"/>
 <path class="guides" d="M201 141V480M571 141V480M386 50V565M294 110V480M478 110V480" stroke="#f6cf62" stroke-dasharray="3 7" stroke-opacity=".3"/>
 ${plates}
 <path class="beacon" d="M386 201 581 313 386 425 191 313Z" stroke="#fbd15d" stroke-width="2"/>
 </svg>`
}

// Only a confirmed, interactive login reaches here. Leave the scene in place
// while the project list loads, so slow responses never expose a blank frame.
export async function confirmLogin(){
 const box=document.querySelector('#app.signin .welcome')
 if(!box)return
 box.querySelectorAll('input[type=password]').forEach(e=>{e.value=''})
 const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
 if(!reduced){
   // Continue from each layer's actual position, even mid-cycle.
   const planes=[...box.querySelectorAll('.plane')]
   const positions=planes.map(p=>getComputedStyle(p).transform)
   planes.forEach((p,i)=>p.style.setProperty('--start',positions[i]))
 }
 box.querySelector('.sign-form').inert=true
 box.classList.add('is-confirmed')
 const status=box.querySelector('.entry-state')
 status.textContent='已登录，正在打开工程库'
 if(reduced)return
 const transition=box.querySelector('.confirmed').getAnimations()[0]
 if(transition)await Promise.race([transition.finished.catch(()=>{}),new Promise(r=>setTimeout(r,1050))])
}
