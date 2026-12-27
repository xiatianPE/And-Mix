.text
.global _start
.type _start, %function
_start:
  bl am_apple_schedule_smoke
  mov x8, #93
  svc #0
.size _start, .-_start

.global am_smoke_write
.type am_smoke_write, %function
am_smoke_write:
  mov x2, x1
  mov x1, x0
  mov x0, #1
  mov x8, #64
  svc #0
  ret
.size am_smoke_write, .-am_smoke_write

.global am_smoke_cpu_clock
.type am_smoke_cpu_clock, %function
am_smoke_cpu_clock:
  mov x1, x0
  mov x0, #3
  mov x8, #113
  svc #0
  ret
.size am_smoke_cpu_clock, .-am_smoke_cpu_clock
.section .note.GNU-stack,"",%progbits
