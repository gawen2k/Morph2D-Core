#include "morph2d/dynamics.hpp"

#include <algorithm>
#include <cmath>

namespace morph2d {

void Chain::step(Material m, double wind, double acceleration, Stop mid, Stop end) {
    auto in = [](double v, double lo, double hi) { return v >= lo && v <= hi; };
    auto valid = [&](Stop s) { return in(s.low,-1,1) && in(s.high,s.low,1); };
    if (!(in(m.mass,.05,20) && in(m.stiffness,1,900) && in(m.damping,.05,2)
          && in(m.drag,0,5) && in(m.gravity,0,200) && in(m.bend,0,1) && in(m.friction,0,1)
          && in(wind,-4,4) && in(acceleration,-1000,1000) && valid(mid) && valid(end)))
        throw Diagnostic{"invalid_dynamics","chain","material/input","invalid","bounded finite values"};

    // Implicit restoring force and drag keep stiff, low-mass materials stable.
    constexpr double dt = 1./120;
    auto step_section = [&](Section& node, Stop stop, double rest, double force, double k) {
        double omega2 = k/m.mass + m.gravity;
        double drag = 2*m.damping*std::sqrt(omega2);
        double a = (force + k*(rest-node.x))/m.mass - m.gravity*node.x;
        node.velocity = (node.velocity + dt*a)/(1 + dt*drag + dt*dt*omega2);
        double x = node.x + dt*node.velocity;
        node.x = std::clamp(x,stop.low,stop.high);
        if (node.x != x) node.velocity *= -.15*(1-m.friction);
    };
    double drive = 40*m.drag*wind - m.mass*acceleration;
    step_section(middle,mid,0,.48*drive,m.stiffness);
    step_section(tip,end,middle.x*(1-.4*m.bend),drive,m.stiffness*(1-.65*m.bend));
}
} // namespace morph2d
