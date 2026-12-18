#include "morph2d/motion.hpp"

#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>

using namespace morph2d;

void check(bool ok) {
    if (!ok) throw std::runtime_error("motion mismatch");
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::ifstream file(argv[1]);
    auto model = Model::load(std::string(std::istreambuf_iterator<char>(file), {}));
    Clip turn{{{"tilt", {{0,0},{.5,30},{1,30}}}, {"bend", {{0,0},{.5,1},{1,1}}}}};
    Motion a(model,{turn},{{"bend",12}}), b=a, seek=a, plain(model,{turn});
    double peak=0, settled=0;
    for (int i=1; i<=90; ++i) {
        a.advance(1./30);
        b.advance(1./60);
        b.advance(1./60);
        seek.seek(i/30.);
        plain.advance(1./30);
        double value=a.pose().value();
        check(value == b.pose().value() && value == seek.pose().value());
        check(a.pose().evaluate() == b.pose().evaluate());
        check(a.pose().render() == seek.pose().render());
        double lag=14*std::abs(plain.pose().value()-value);
        peak=std::max(peak,lag);
        if (i>=15 && lag>.01) settled=(i+1)/30.;
        if (i==15) check(value < .9 && plain.pose().value()==1);
    }
    check(peak>4 && settled<2 && std::abs(a.pose().value()-1)<1e-9);
    std::cout << "peak_lag_px=" << peak << " settled_at_s=" << settled << '\n';
    a.pause(true);
    a.advance(12);
    check(a.time()<3.01);
    a.seek(.25);
    a.override_value("bend",.4);
    check(a.pose().value()==.4);
    a.override_value("bend",{});
    a.stop();
    check(a.time()==0 && a.pose().value()==0);
    a.pause(false);
    a.advance(120);
    check(std::abs(a.pose().value()-1)<1e-10);
    Clip lower{{{"bend", {{0,0},{.5,1},{1,0}}}},0,true};
    Clip upper{{{"tilt", {{0,30},{.5,30}}}},.25,false,.1,.1};
    Motion layers(model,{lower,upper});
    layers.advance(.3);
    check(std::abs(layers.pose().value("tilt")-15)<1e-9);
    layers.advance(.2);
    check(layers.pose().value()==1 && layers.pose().value("tilt")==30);
    layers.advance(.5);
    check(layers.pose().value()==0 && layers.pose().value("tilt")==0);
    try { layers.seek(-1); check(false); } catch (const Diagnostic&) {}
    check(layers.time()==1);
    try { Motion bad(model,{turn},{{"bend",-1}}); check(false); } catch (const Diagnostic&) {}
    turn.loop=true;
    try { Motion bad(model,{turn}); check(false); } catch (const Diagnostic&) {}
}
